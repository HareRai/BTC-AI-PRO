import { decodeLocalDraft, localRiskKey, type PrivateRiskStorage } from "./localRiskSettings";
import { profile } from "./strategy";

/** Explicit one-use selection of a v16-compatible locally saved draft.
 * Never changes SecureStore keys or contents; never logs the private values.
 * The native pane must still own and revoke its own profile/revision. */
type Token = Readonly<{ epoch: number }>;
type Pending = { token: Token; raw: string };
type BeginResult = { status: "confirm"; token: Token } | { status: "missing" | "invalid" | "stale" };
type ConfirmResult = { status: "selected"; riskDraft: string } | { status: "changed" | "invalid" | "stale" };

function checked(raw: string) {
  const d = decodeLocalDraft(raw);
  // v16's actual saveLocalDraft writes exactly this canonical representation.
  // This also rejects duplicate JSON keys, noncanonical extras and substitutes.
  if (JSON.stringify(d) !== raw) throw Error("invalid saved local profile");
  const riskDraft = JSON.stringify(profile(d.form, d.enabled));
  if (riskDraft.length > 4096) throw Error("invalid risk draft size");
  return riskDraft;
}

export class ExplicitProfileSelection {
  private epoch = 0;
  private pending: Pending | null = null;
  private confirming: Pending | null = null;

  revoke() {
    this.epoch++;
    this.pending = null;
    this.confirming = null;
  }

  cancel(token: Token) {
    if (this.pending?.token === token || this.confirming?.token === token) this.revoke();
  }

  async begin(storage: Pick<PrivateRiskStorage, "getItemAsync">): Promise<BeginResult> {
    this.revoke();
    const token = Object.freeze({ epoch: this.epoch });
    try {
      const raw = await storage.getItemAsync(localRiskKey);
      if (token.epoch !== this.epoch) return { status: "stale" };
      if (raw === null) return { status: "missing" };
      checked(raw);
      this.pending = { token, raw };
      return { status: "confirm", token };
    } catch {
      return { status: token.epoch === this.epoch ? "invalid" : "stale" };
    }
  }

  async confirm(storage: Pick<PrivateRiskStorage, "getItemAsync">, token: Token): Promise<ConfirmResult> {
    if (this.confirming?.token === token) {
      // Duplicate confirmation of the same epoch invalidates its in-flight read.
      this.revoke();
      return { status: "stale" };
    }
    const expected = this.pending;
    if (expected?.token !== token || token.epoch !== this.epoch) return { status: "stale" };
    this.pending = null;
    this.confirming = expected;
    try {
      const raw = await storage.getItemAsync(localRiskKey);
      if (token.epoch !== this.epoch || this.confirming !== expected) return { status: "stale" };
      if (raw === null || raw !== expected.raw) {
        this.revoke();
        return { status: "changed" };
      }
      const riskDraft = checked(raw);
      this.revoke(); // one-use, no raw profile retained after selection
      return { status: "selected", riskDraft };
    } catch {
      if (token.epoch !== this.epoch || this.confirming !== expected) return { status: "stale" };
      this.revoke();
      return { status: "invalid" };
    }
  }
}
