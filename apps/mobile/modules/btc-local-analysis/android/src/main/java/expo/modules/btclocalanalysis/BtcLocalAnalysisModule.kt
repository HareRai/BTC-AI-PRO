package expo.modules.btclocalanalysis

import android.content.Context
import android.widget.LinearLayout
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import expo.modules.kotlin.views.ExpoView

class BtcLocalAnalysisView(context: Context, appContext: AppContext) : ExpoView(context, appContext) {
  override val shouldUseAndroidLayout = true
  private val pane = ClosedAnalysisPane(context)
  init {
    addView(pane, LinearLayout.LayoutParams(-1, -1))
  }
  fun applyDark(value: Boolean) = pane.setDark(value)
  fun applyRiskDraft(value: String) = pane.setRiskDraft(value)
}

class BtcLocalAnalysisModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("BtcLocalAnalysis")
    Function("available") {
      appContext.reactContext?.assets?.list("btc-local")?.contains("pyodide.asm.wasm") == true
    }
    View(BtcLocalAnalysisView::class) {
      Prop("riskDraft") { view: BtcLocalAnalysisView, value: String -> view.applyRiskDraft(value) }
      Prop("dark") { view: BtcLocalAnalysisView, value: Boolean -> view.applyDark(value) }
    }
  }
}
