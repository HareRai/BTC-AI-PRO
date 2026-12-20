import { Page } from "../src/view";
import { StrategyList } from "../src/StrategyPanel";

export default function Screen() {
  return (
    <Page title="策略中心">
      <StrategyList />
    </Page>
  );
}
