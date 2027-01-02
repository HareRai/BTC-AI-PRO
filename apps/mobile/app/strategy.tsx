import { Page } from "../src/view";
import { LocalRiskDraftPanel } from "../src/LocalRiskDraftPanel";
import { direct } from "../src/feed";
import { StrategyList } from "../src/StrategyPanel";

export default function Screen() {
  return (
    <Page title="策略中心">
      {direct && <LocalRiskDraftPanel />}
      <StrategyList />
    </Page>
  );
}
