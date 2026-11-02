# Literature Review: Multi-Agent Software Engineering and Structure-Aware Adaptive Orchestration

## 1. Introduction & Thematic Scope

The integration of Large Language Models (LLMs) into software engineering has evolved from simple autocompletion tools into autonomous agents and multi-agent collaborative frameworks capable of resolving repository-level issues. However, existing multi-agent software engineering systems predominantly operate under **fixed-topology workflows**—deploying the same heavy committee of agents regardless of whether a task requires fixing an isolated one-line syntax bug or performing an architectural refactoring across a heavily coupled module hierarchy.

This literature review systematically investigates the foundations, methodologies, and state-of-the-art developments across four interconnected research domains:
1. **Multi-Agent LLM Systems for Software Engineering**: Frameworks modeling software development as collaborative multi-agent communication or standardized operating procedures.
2. **Adaptive Agent & Dynamic Workflow Orchestration**: Methods for dynamically configuring, cascading, or optimizing multi-agent execution paths.
3. **Repository-Level Static Analysis & Dependency Graphs**: AST-based code complexity metrics, static call graphs, and blast-radius modeling for code understanding.
4. **Automated Code Modification, Verification & Explanation**: Pre/post-modification verification, syntax preservation, and faithful explanation generation, particularly under resource-constrained local models.

---

## 2. Comparative Matrix of State-of-the-Art Frameworks

| Method / Framework | Venue & Year | Core Approach | Static Structure Awareness | Adaptive Workflow Routing | Complexity Metric Formulation | Local / Offline Model Focus | Primary Limitations |
|:---|:---|:---|:---|:---|:---|:---|:---|
| **MetaGPT** (Hong et al.) | ICLR 2024 | Standardized Operating Procedures (SOPs) with assembly-line roles (PM, Architect, Engineer) | Minimal (doc templates, file lists) | ❌ None (Static waterfall pipeline) | ❌ None | ❌ Cloud / High-end API only | Massive token overhead on small edits; static multi-role communication bottlenecks. |
| **ChatDev** (Qian et al.) | ACL 2024 | Multi-turn communicative dialogue chains with de-hallucination | ❌ None (Raw textual prompts) | ❌ None (Fixed 4-phase sequential chat) | ❌ None | ❌ Cloud API only | Uniform conversational pipeline; lacks repository graph context or structural metrics. |
| **SWE-agent** (Yang et al.) | NeurIPS 2024 | Agent-Computer Interface (ACI) with CLI navigation, viewing, and testing | ⚠️ Reactive (Search/grep tool calls) | ❌ None (Single agent in reactive loop) | ❌ None | ⚠️ Feasible but requires high-capacity LLMs | Purely reactive search; no a priori complexity gating; prone to looping on complex dependencies. |
| **AutoCodeRover** (Zhang et al.) | ISSTA 2024 | AST-based code search combined with spectrum-based fault localization | ✅ High (AST symbol search at class/method level) | ❌ None (Fixed search $\rightarrow$ patch pipeline) | ❌ None (Fault localization ranks, not complexity) | ⚠️ Tested with GPT-4 / high-capacity LLMs | Specializes in fault localization; lacks adaptive multi-agent orchestration or blast-radius scoring. |
| **CodeR** (Chen et al.) | arXiv 2024 | Pre-specified task graphs across specialized roles (Reproducer, Localizer, Editor, Verifier) | ⚠️ Moderate (AST retrieval in localizer) | ❌ None (Fixed pre-defined JSON task graph) | ❌ None | ❌ Cloud API primarily | Every issue traverses the full task graph regardless of complexity; no dynamic topology pruning. |
| **EvoAgentX** (Yuan et al.) | arXiv 2025 | Evolving agentic workflows using MAS optimizers (TextGrad, AFlow, MIPRO) | ⚠️ Low (General text/tool workflow graphs) | ⚠️ Evolutionary (Offline workflow optimization) | ❌ None (Task loss, not structural metrics) | ✅ Supports local models via LiteLLM | Optimization is offline/iterative; lacks zero-shot a priori structural routing on code complexity. |
| **FrugalGPT / RouteLLM** (Chen et al. / Ong et al.) | NeurIPS 2023 / arXiv 2024 | Prompt-based model cascading and classifier routing | ❌ None (Natural language prompts only) | ⚠️ Model-level cascade (not agent topology) | ⚠️ Prompt difficulty / cost prediction | ⚠️ Routes to small vs. large models | Routes between *models* (e.g. GPT-3.5 vs GPT-4), not *workflow topologies*; unaware of repository call graphs. |
| **RepoAgent** (Luo et al.) | arXiv 2024 | AST and topological call-graph traversal for code documentation | ✅ High (Global call graph and topological order) | ❌ None (Deterministic documentation queue) | ❌ None | ⚠️ Cloud / API based | Restricted to documentation generation; does not orchestrate multi-agent code modification or repair. |
| **Our Work (Structure-Aware Adaptive Orchestrator)** | 2026 | Neuro-symbolic composite complexity scoring ($C$) routing to LOW/MEDIUM/HIGH topologies | ✅ High (Tree-sitter CST/AST + DiGraph blast radius & fan-in) | ✅ Dynamic A Priori (Tier-based topology routing) | ✅ Unified convex composite function ($0.35 S_{\text{local}} + 0.65 S_{\text{structural}}$) | ✅ 100% Local Ollama (`qwen2.5-coder:1.5b`), resilient parsing | Evaluation currently focused on synthetic/unit benchmarks; requires macro SWE-bench validation. |

---

## 3. Thematic Literature Review

### A. Multi-Agent LLM Systems for Software Engineering

The software engineering domain has observed rapid adoption of multi-agent paradigms:

1. **MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework**  
   *Citation*: Sirui Hong, Mingchen Zhuge, Jonathan Chen, Xiawu Zheng, Cheng Cheng, Ceyao Zhang, Jinlin Wang, Zili Wang, Steven Hoi, Chenglin Wu. *ICLR 2024*. [arXiv:2308.00352](https://arxiv.org/abs/2308.00352).  
   *Approach*: MetaGPT incorporates human Software Engineering Standard Operating Procedures (SOPs) into agent workflows. It assigns distinct persona prompts (Product Manager, Architect, Project Manager, Engineer, QA) who produce structured documents (PRDs, system designs, API specifications, code).  
   *Strengths*: Dramatically reduces hallucination in greenfield project generation through structured schema enforcement and document handoffs.  
   *Limitations*: The pipeline is fundamentally static. When presented with an isolated one-line bug fix, MetaGPT still activates architects and project managers, incurring prohibitive token overhead and latency. It contains no mechanism to inspect the underlying AST or call graph before choosing an agent topology.

2. **Communicative Agents for Software Development (ChatDev)**  
   *Citation*: Chen Qian, Xin Cong, Wei Liu, Cheng Yang, Weize Chen, Yusheng Su, Yufan Dang, Jiahao Li, Juyuan Xu, Dahai Li, Zhiyuan Liu, Maosong Sun. *ACL 2024*. [arXiv:2307.07924](https://arxiv.org/abs/2307.07924).  
   *Approach*: Models software creation as an interactive multi-agent dialogue organized into sequential phases: Designing, Coding, Testing, and Documenting. Utilizes "chat chains" where sub-roles engage in multi-turn communicative de-hallucination.  
   *Strengths*: Demonstrates that peer review and collaborative dialogue between developer and tester agents significantly improve syntactic validity.  
   *Limitations*: ChatDev cannot dynamically adjust its communication graph based on code structural complexity. It treats all software tasks as homogeneous multi-turn dialogues, rendering it inefficient for repository-level maintenance.

3. **SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering**  
   *Citation*: John Yang, Carlos E. Jimenez, Alexander Wettig, Shunyu Yao, Karthik Narasimhan, Ofir Press. *NeurIPS 2024*. [arXiv:2405.15793](https://arxiv.org/abs/2405.15793).  
   *Approach*: Focuses on the Agent-Computer Interface (ACI), designing customized shell tools that allow an LLM agent to navigate directories, inspect files with line numbering, issue regex searches, and run tests on SWE-bench.  
   *Strengths*: Establishes that specialized tool interfaces prevent LLMs from being overwhelmed by large files.  
   *Limitations*: SWE-agent employs a monolithic agent loop operating reactively. It does not calculate an upfront complexity score or structure graph, often burning context window tokens searching through irrelevant files when targeting heavily coupled code.

4. **AutoCodeRover: Autonomous Program Improvement**  
   *Citation*: Yuntong Zhang, Haifeng Ruan, Zhiyu Fan, Abhik Roychoudhury. *ISSTA 2024*. [arXiv:2404.05427](https://arxiv.org/abs/2404.05427).  
   *Approach*: Combines LLMs with program structure analysis. It parses code into ASTs to enable class-level and method-level navigation, integrating spectrum-based fault localization (SBFL) to diagnose bugs.  
   *Strengths*: Demonstrates that program structure (AST representations) allows agents to pinpoint bug locations far more effectively than flat text search.  
   *Limitations*: AutoCodeRover focuses on the *search and fault localization* stage. Its modification workflow is fixed; it does not compute a unified complexity score to scale workflow topology (e.g., deciding whether impact analysis or multi-agent verification is necessary).

5. **CodeR: Issue Resolving with Multi-Agent and Task Graphs**  
   *Citation*: Dong Chen, Shaoxin Lin, Muxi Diao, Zongshuai Li, Hanwen Hu, et al. *arXiv preprint arXiv:2406.01304, 2024*. [arXiv:2406.01304](https://arxiv.org/abs/2406.01304).  
   *Approach*: Organizes multi-agent issue resolution using pre-defined task graphs. The roles (Manager, Reproducer, Fault Localizer, Editor, Verifier) execute sequentially according to a strict graph schema.  
   *Strengths*: Avoids unstructured multi-agent communication loops by strictly adhering to a directed task graph, achieving 28.33% on SWE-bench Lite.  
   *Limitations*: The task graph is pre-specified and uniform. Every issue undergoes the identical sequence of reproduction, localization, editing, and verification regardless of whether the change has zero dependents or dozens of downstream callers.

---

### B. Adaptive Agent & Dynamic Workflow Orchestration

1. **EvoAgentX: An Automated Framework for Evolving Agentic Workflows**  
   *Citation*: S. Yuan, et al. *arXiv preprint arXiv:2507.03616, 2025*. [arXiv:2507.03616](https://arxiv.org/abs/2507.03616).  
   *Approach*: Introduces a modular 5-layer framework (Basic, Agent, Workflow, Evolving, Evaluation) incorporating optimization algorithms (TextGrad, AFlow, MIPRO) to evolve workflow structures and prompts iteratively over time.  
   *Strengths*: Highly extensible, supports diverse LLM backends via LiteLLM, and provides programmatic graph abstractions (`WorkFlowGraph`, `WorkFlowNode`).  
   *Limitations*: Evolution in EvoAgentX is an *offline training/optimization process* requiring historical benchmark runs and ground truth evaluators. It lacks an *online, zero-shot, a priori gating mechanism* that inspects a raw code snippet or repository graph and instantaneously instantiates an appropriately sized workflow topology.

2. **FrugalGPT and RouteLLM (Model Cascading & Gating)**  
   *Citations*:  
   - Lingjiao Chen, Matei Zaharia, James Zou. *FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance*. NeurIPS 2023. [arXiv:2305.05176](https://arxiv.org/abs/2305.05176).  
   - Isaac Ong, et al. *RouteLLM: Learning to Route LLMs with Preference Data*. arXiv 2024. [arXiv:2406.18665](https://arxiv.org/abs/2406.18665).  
   *Approach*: Routes incoming queries between inexpensive smaller models (e.g. GPT-3.5) and powerful expensive models (e.g. GPT-4) based on predicted query difficulty or scoring classifiers.  
   *Strengths*: Cuts API inference costs by 50–70% while matching top-tier performance on natural language benchmarks.  
   *Limitations*: These frameworks operate strictly at the *model selection tier* for single-turn prompts. They have no concept of software engineering topology, AST complexity, blast radius, or multi-agent delegation graphs.

3. **AFlow: Automating Agentic Workflow Generation**  
   *Citation*: Jiayi Zhang, et al. *arXiv preprint arXiv:2410.10762, 2024*.  
   *Approach*: Uses Monte Carlo Tree Search (MCTS) to explore the space of agentic workflow code operators (e.g., ensemble, debate, reflect) to find the best-performing topology for a given task family.  
   *Strengths*: Discovers non-trivial workflow topologies that outperform human-engineered baselines on GSM8K and HumanEval.  
   *Limitations*: MCTS search is computationally expensive and produces a single optimized topology per *dataset*. It does not perform dynamic per-instance routing based on the static complexity of individual code files.

---

### C. Static Code Analysis, Graph Modeling & Blast Radius

1. **RepoCoder: Repository-Level Code Completion Through Iterative Retrieval and Generation**  
   *Citation*: Fengji Zhang, Bei Chen, Yuxiang Zhang, Jacky Keung, Jin Liu, Daoguang Zan, Maoquan Wang, Jian-Guang Lou. *NeurIPS 2023*. [arXiv:2303.12570](https://arxiv.org/abs/2303.12570).  
   *Approach*: Formulates repository-level code completion as an iterative retrieval-generation process using lexical and semantic retrieval across repository context.  
   *Strengths*: Significantly improves next-token completion accuracy by bringing cross-file context into prompt windows.  
   *Limitations*: Operates at token completion time; does not build topological call graphs, compute blast radius, or orchestrate multi-agent workflows.

2. **RepoAgent: An LLM-Powered Open-Source Framework for Repository-level Code Documentation Generation**  
   *Citation*: Qinyu Luo, et al. *arXiv preprint arXiv:2402.16667, 2024*. [arXiv:2402.16667](https://arxiv.org/abs/2402.16667).  
   *Approach*: Extracts global repository call graphs using static AST analysis and traverses modules in topological order to generate and update documentation.  
   *Strengths*: Demonstrates that hierarchical call graphs are essential for understanding dependency relationships in large repositories.  
   *Limitations*: Confined strictly to passive documentation synthesis. It does not perform code modification, syntax/signature diff verification, or adaptive workflow routing.

---

### D. Small Local Code LLMs & Output Reliability

1. **Qwen2.5-Coder: Technical Report**  
   *Citation*: Qwen Team. *arXiv preprint arXiv:2409.12186, 2024*.  
   *Relevance*: Qwen2.5-Coder demonstrates state-of-the-art code generation among open-weights models, with the 1.5B variant matching much larger models on HumanEval.  
   *Known Failure Mode in Agentic Loops*: While 1.5B models generate highly accurate Python syntax, empirical testing in multi-agent frameworks (such as EvoAgentX `CustomizeAction`) reveals that small models are prone to format drift during open-ended multi-paragraph prose generation. They frequently omit trailing boundary tags (e.g. `</answer>`) when concluding a natural explanation. When met with negative retry prompts (`ANSWER_HINT`), they exhibit negative instruction fixation, emitting `<no_answer>` instead of retrying cleanly.

---

## 4. Synthesis of What Is Established in the State of the Art

Across the reviewed literature, four major consensus findings emerge:
1. **Multi-agent collaboration outperforms single-agent generation on complex tasks**, but incurs heavy token and latency costs when applied indiscriminately (MetaGPT, ChatDev, CodeR).
2. **Program structure (ASTs, call graphs) significantly improves LLM navigation and localization** compared to unstructured semantic text search (AutoCodeRover, RepoAgent).
3. **Model and prompt routing saves resources on heterogeneous workloads**, but existing routing is restricted to model cascades (FrugalGPT, RouteLLM) or offline dataset-level searches (AFlow).
4. **No existing framework bridges static dependency analysis with dynamic multi-agent topology routing**, leaving a clear gap between deterministic static analysis and agentic orchestration.
