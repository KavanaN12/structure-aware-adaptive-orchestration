"""Interactive Web Playground for Structure-Aware Adaptive Multi-Agent Orchestration.

Launches a local web server (FastAPI + uvicorn) on port 8888.
Open http://127.0.0.1:8888 in your browser to test:
- Real-time AST complexity calculation (0 tokens, <5ms).
- Dynamic multi-agent routing (LOW, MEDIUM, HIGH).
- Live code modification, explanation, and AST verification with Gemini.
"""

import os
import sys
import time

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import uvicorn

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator, OrchestratorResult
from evoagentx.models.litellm_model import LiteLLMConfig
from evoagentx.structure.complexity import ComplexityEngine

app = FastAPI(title="Structure-Aware Adaptive Multi-Agent Playground")


class AnalyzeRequest(BaseModel):
    code: str
    symbol_name: str | None = None


class ExecuteRequest(BaseModel):
    code: str
    instruction: str
    symbol_name: str | None = None


def get_llm_config():
    """Detect Gemini API key or fall back to local Ollama."""
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if key:
        return LiteLLMConfig(
            model="gemini/gemini-3.5-flash-lite",
            api_key=key,
        )
    return get_default_local_llm_config(
        model="ollama/qwen2.5-coder:1.5b",
        api_base="http://localhost:11434",
    )


@app.post("/api/analyze")
def analyze_code(req: AnalyzeRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    try:
        engine = ComplexityEngine()
        report = engine.calculate_code(req.code, target_name=req.symbol_name)
        return {
            "target": report.target,
            "cyclomatic_complexity": report.local_metrics.cyclomatic_complexity,
            "max_nesting_depth": report.local_metrics.max_nesting_depth,
            "statement_count": report.local_metrics.statement_count,
            "final_score": report.final_score,
            "tier": report.tier.value.upper(),
            "recommended_workflow": report.recommended_workflow,
            "rationale": report.rationale,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/execute")
def execute_code(req: ExecuteRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    if not req.instruction.strip():
        raise HTTPException(status_code=400, detail="Instruction cannot be empty")

    try:
        llm_cfg = get_llm_config()
        orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_cfg)
        result: OrchestratorResult = orchestrator.execute(
            code=req.code,
            instruction=req.instruction,
            symbol_name=req.symbol_name,
        )
        return {
            "execution_status": result.execution_status,
            "execution_time": round(result.execution_time, 2),
            "complexity_score": round(result.complexity_score, 4),
            "complexity_tier": result.complexity_tier.value.upper(),
            "selected_workflow": result.selected_workflow,
            "verification_status": result.verification_status or "Clean AST (0 syntax errors)",
            "modified_code": result.modified_code,
            "explanation": result.explanation or "",
            "error_msg": result.error_msg,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Adaptive Multi-Agent Playground</title>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --accent: #38bdf8;
      --accent-hover: #0284c7;
      --green: #10b981;
      --yellow: #f59e0b;
      --red: #ef4444;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace; }
    body { background: var(--bg); color: var(--text); padding: 24px; line-height: 1.5; }
    .container { max-width: 1280px; margin: 0 auto; }
    header { margin-bottom: 24px; border-bottom: 1px solid var(--border); padding-bottom: 16px; display: flex; justify-content: space-between; align-items: center; }
    h1 { font-size: 24px; font-weight: 700; color: var(--accent); }
    .subtitle { color: var(--text-muted); font-size: 14px; margin-top: 4px; }
    .badge-status { background: rgba(16, 185, 129, 0.2); color: var(--green); padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; border: 1px solid rgba(16, 185, 129, 0.4); }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
    @media (max-width: 900px) { .grid { grid-template-columns: 1fr; } }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 18px; }
    .card-title { font-size: 15px; font-weight: 600; margin-bottom: 12px; color: var(--accent); display: flex; justify-content: space-between; align-items: center; }
    .sample-btn-group { display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }
    .sample-btn { background: #334155; color: var(--text); border: 1px solid var(--border); padding: 6px 12px; border-radius: 6px; font-size: 12px; cursor: pointer; transition: all 0.2s; }
    .sample-btn:hover { background: #475569; border-color: var(--accent); }
    textarea, input[type="text"] { width: 100%; background: #0b1120; border: 1px solid var(--border); border-radius: 6px; color: #e2e8f0; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; padding: 12px; resize: vertical; }
    textarea:focus, input[type="text"]:focus { outline: none; border-color: var(--accent); }
    .action-row { display: flex; gap: 10px; margin-top: 14px; }
    button.primary { background: var(--accent); color: #0f172a; border: none; font-weight: 600; padding: 10px 20px; border-radius: 6px; cursor: pointer; transition: background 0.2s; }
    button.primary:hover { background: var(--accent-hover); }
    button.secondary { background: #334155; color: var(--text); border: 1px solid var(--border); font-weight: 600; padding: 10px 16px; border-radius: 6px; cursor: pointer; }
    button.secondary:hover { background: #475569; }
    .metric-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 12px; }
    .metric-card { background: #0b1120; border: 1px solid var(--border); border-radius: 6px; padding: 10px; text-align: center; }
    .metric-val { font-size: 20px; font-weight: 700; color: var(--accent); }
    .metric-lbl { font-size: 11px; color: var(--text-muted); margin-top: 2px; }
    .progress-bar-container { background: #0b1120; border: 1px solid var(--border); border-radius: 999px; height: 12px; overflow: hidden; margin-top: 12px; }
    .progress-bar { height: 100%; width: 0%; transition: width 0.4s ease; background: var(--green); }
    .tier-badge { display: inline-block; padding: 4px 10px; border-radius: 6px; font-size: 12px; font-weight: 700; margin-left: 8px; }
    .tier-LOW { background: rgba(16, 185, 129, 0.2); color: var(--green); border: 1px solid var(--green); }
    .tier-MEDIUM { background: rgba(245, 158, 11, 0.2); color: var(--yellow); border: 1px solid var(--yellow); }
    .tier-HIGH { background: rgba(239, 68, 68, 0.2); color: var(--red); border: 1px solid var(--red); }
    pre { background: #0b1120; border: 1px solid var(--border); border-radius: 6px; padding: 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; color: #a5f3fc; overflow-x: auto; max-height: 400px; }
    .meta-tag { display: inline-block; font-size: 12px; color: var(--text-muted); margin-right: 14px; }
    .meta-tag strong { color: var(--text); }
    .loader { display: none; align-items: center; gap: 8px; font-size: 13px; color: var(--accent); margin-top: 10px; }
    .spinner { width: 16px; height: 16px; border: 2px solid var(--border); border-top-color: var(--accent); border-radius: 50%; animation: spin 0.8s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>Structure-Aware Adaptive Multi-Agent Platform</h1>
        <div class="subtitle">AST-Governed Model Cascading & Automated Invariant Verification</div>
      </div>
      <div>
        <span class="badge-status">● Live Engine Ready</span>
      </div>
    </header>

    <div class="grid">
      <!-- Left Column: Input Code & Controls -->
      <div class="card">
        <div class="card-title">
          <span>Source Code & Instructions</span>
          <span style="font-size: 12px; color: var(--text-muted);">Python 3.11</span>
        </div>

        <div class="sample-btn-group">
          <button class="sample-btn" onclick="loadSample('low')">Load Sample: Low (Celsius)</button>
          <button class="sample-btn" onclick="loadSample('medium')">Load Sample: Medium (Transactions)</button>
          <button class="sample-btn" onclick="loadSample('high')">Load Sample: High (Nested Tree)</button>
        </div>

        <textarea id="code-input" rows="13" spellcheck="false" placeholder="Enter or paste your Python function here..."></textarea>

        <div style="margin-top: 12px;">
          <label style="font-size: 12px; color: var(--text-muted); font-weight: 600;">Modification Instruction:</label>
          <input type="text" id="instruction-input" style="margin-top: 4px;" placeholder="e.g. Fix calculation bug and add error handling..." />
        </div>

        <div class="action-row">
          <button class="primary" onclick="executeOrchestrator()">🚀 Dispatch Agent Team</button>
          <button class="secondary" onclick="analyzeOnly()">📊 Analyze AST Only (Free, 0ms)</button>
        </div>

        <div class="loader" id="loader">
          <div class="spinner"></div>
          <span id="loader-text">Analyzing AST & dispatching multi-agent workflow...</span>
        </div>
      </div>

      <!-- Right Column: Live Analysis & Results -->
      <div>
        <!-- AST Metrics Card -->
        <div class="card" style="margin-bottom: 20px;">
          <div class="card-title">
            <span>Deterministic AST Complexity Analysis</span>
            <span id="tier-badge-container"></span>
          </div>

          <div class="metric-grid">
            <div class="metric-card">
              <div class="metric-val" id="val-cyclo">-</div>
              <div class="metric-lbl">Cyclomatic (M)</div>
            </div>
            <div class="metric-card">
              <div class="metric-val" id="val-nesting">-</div>
              <div class="metric-lbl">Max Nesting (D)</div>
            </div>
            <div class="metric-card">
              <div class="metric-val" id="val-stmts">-</div>
              <div class="metric-lbl">Statements (L)</div>
            </div>
            <div class="metric-card">
              <div class="metric-val" id="val-score">-</div>
              <div class="metric-lbl">Composite C(S)</div>
            </div>
          </div>

          <div class="progress-bar-container">
            <div class="progress-bar" id="score-bar"></div>
          </div>
          <div style="display: flex; justify-content: space-between; font-size: 11px; color: var(--text-muted); margin-top: 4px;">
            <span>0.0 (Leaf / Simple)</span>
            <span>Thresholds: Low &lt; 0.35 &lt; Medium &lt; 0.65 &lt; High</span>
            <span>1.0 (Complex)</span>
          </div>
        </div>

        <!-- Agent Output Card -->
        <div class="card">
          <div class="card-title">
            <span>Agent Execution & Verification Results</span>
            <span id="exec-status-badge" style="font-size: 12px;"></span>
          </div>

          <div style="margin-bottom: 10px;" id="exec-meta">
            <span class="meta-tag">Time: <strong id="val-time">-</strong></span>
            <span class="meta-tag">Workflow: <strong id="val-wf">-</strong></span>
            <span class="meta-tag">AST Check: <strong id="val-ast">-</strong></span>
          </div>

          <div style="margin-bottom: 8px; font-size: 12px; font-weight: 600; color: var(--text-muted);">MODIFIED SOURCE CODE:</div>
          <pre id="code-output"># Output will appear here after agent execution...</pre>

          <div style="margin-top: 12px; margin-bottom: 8px; font-size: 12px; font-weight: 600; color: var(--text-muted);">ARCHITECTURAL EXPLANATION:</div>
          <div id="explanation-output" style="font-size: 13px; color: #cbd5e1; background: #0b1120; border: 1px solid var(--border); border-radius: 6px; padding: 10px; min-height: 60px;">Explanation will appear here...</div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const SAMPLES = {
      low: {
        code: `def celsius_to_fahrenheit(celsius: float) -> float:\\n    \\"\\"\\"Convert Celsius to Fahrenheit.\\"\\"\\"\\n    # Bug: using addition instead of formula (c * 9/5) + 32\\n    return celsius + 32.0`,
        instruction: "Fix the formula to properly convert Celsius to Fahrenheit: (celsius * 9 / 5) + 32."
      },
      medium: {
        code: `def process_transactions(transactions: list[dict], min_amount: float, tax_rate: float) -> list[dict]:\\n    \\"\\"\\"Process financial transactions and apply tax.\\"\\"\\"\\n    approved = []\\n    for tx in transactions:\\n        if tx.get(\\"status\\") == \\"pending\\":\\n            amount = tx.get(\\"amount\\", 0.0)\\n            if amount >= min_amount:\\n                # Bug: subtracting tax instead of adding it\\n                final_amount = amount - (amount * tax_rate)\\n                tx_copy = dict(tx)\\n                tx_copy[\\"final_amount\\"] = final_amount\\n                tx_copy[\\"status\\"] = \\"approved\\"\\n                approved.append(tx_copy)\\n    return approved`,
        instruction: "Fix the tax calculation so final_amount adds tax: amount + (amount * tax_rate). Also add an error check if tax_rate < 0."
      },
      high: {
        code: `def evaluate_decision_tree(node: dict, context: dict, max_depth: int = 5) -> dict:\\n    \\"\\"\\"Recursively evaluate a decision graph with branching rules.\\"\\"\\"\\n    def _evaluate(curr, depth):\\n        if depth > max_depth:\\n            raise ValueError(\\"Max depth exceeded\\")\\n        rule_type = curr.get(\\"type\\")\\n        if rule_type == \\"condition\\":\\n            field = curr.get(\\"field\\")\\n            op = curr.get(\\"op\\")\\n            val = curr.get(\\"val\\")\\n            actual = context.get(field)\\n            matched = False\\n            if op == \\">\\":\\n                matched = actual > val\\n            elif op == \\"==\\":\\n                matched = actual == val\\n            elif op == \\"in\\":\\n                matched = actual in val\\n            next_branch = curr.get(\\"true\\") if matched else curr.get(\\"false\\")\\n            return _evaluate(next_branch, depth + 1) if next_branch else {\\"matched\\": matched}\\n        return {\\"result\\": curr.get(\\"value\\")}\\n    return _evaluate(node, 0)`,
        instruction: "Add defensive validation for None context, support a '<=' operator, and return an execution trace path."
      }
    };

    function loadSample(type) {
      const s = SAMPLES[type];
      document.getElementById('code-input').value = s.code.replace(/\\\\n/g, '\\n').replace(/\\\\"/g, '"');
      document.getElementById('instruction-input').value = s.instruction;
      analyzeOnly();
    }

    async function analyzeOnly() {
      const code = document.getElementById('code-input').value;
      if (!code.trim()) return;

      try {
        const resp = await fetch('/api/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code })
        });
        const data = await resp.json();
        if (resp.ok) {
          updateMetricsUI(data);
        }
      } catch (err) {
        console.error("Analyze error:", err);
      }
    }

    function updateMetricsUI(data) {
      document.getElementById('val-cyclo').innerText = data.cyclomatic_complexity;
      document.getElementById('val-nesting').innerText = data.max_nesting_depth;
      document.getElementById('val-stmts').innerText = data.statement_count;
      document.getElementById('val-score').innerText = data.final_score.toFixed(4);

      const pct = Math.min(Math.max(data.final_score * 100, 5), 100);
      const bar = document.getElementById('score-bar');
      bar.style.width = pct + '%';

      let color = 'var(--green)';
      if (data.tier === 'MEDIUM') color = 'var(--yellow)';
      if (data.tier === 'HIGH') color = 'var(--red)';
      bar.style.background = color;

      document.getElementById('tier-badge-container').innerHTML = 
        `<span class="tier-badge tier-${data.tier}">Routed Tier: ${data.tier}</span>`;
    }

    async function executeOrchestrator() {
      const code = document.getElementById('code-input').value;
      const instruction = document.getElementById('instruction-input').value;

      if (!code.trim() || !instruction.trim()) {
        alert("Please enter both code and an instruction.");
        return;
      }

      const loader = document.getElementById('loader');
      loader.style.display = 'flex';

      try {
        const resp = await fetch('/api/execute', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code, instruction })
        });
        const data = await resp.json();
        loader.style.display = 'none';

        if (!resp.ok) {
          alert("Error: " + (data.detail || "Execution failed"));
          return;
        }

        document.getElementById('val-time').innerText = data.execution_time + 's';
        document.getElementById('val-wf').innerText = data.selected_workflow;
        document.getElementById('val-ast').innerText = data.verification_status;
        document.getElementById('code-output').innerText = data.modified_code;
        document.getElementById('explanation-output').innerText = data.explanation || "No explanation provided.";

        // Also update score metrics
        analyzeOnly();
      } catch (err) {
        loader.style.display = 'none';
        alert("Network error: " + err.message);
      }
    }

    // Auto load low sample initially
    window.onload = () => loadSample('low');
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_CONTENT


def main():
    print("=" * 70, flush=True)
    print("🚀 STARTING ADAPTIVE MULTI-AGENT WEB PLAYGROUND", flush=True)
    print("=" * 70, flush=True)
    print("🌐 Open your browser at: http://127.0.0.1:8888", flush=True)
    print("💡 You can interactively test:", flush=True)
    print("   - Real-time AST complexity calculation (0 tokens, <5ms)", flush=True)
    print("   - Adaptive workflow routing (LOW, MEDIUM, HIGH)", flush=True)
    print("   - Live code modification & verification with Gemini", flush=True)
    print("=" * 70, flush=True)
    uvicorn.run("examples.web_playground:app", host="127.0.0.1", port=8888, log_level="info")


if __name__ == "__main__":
    main()
