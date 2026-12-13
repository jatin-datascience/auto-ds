// agents.js — the agent lists shown by RunProgress (kept in their own file so
// component files only export components, which Vite's fast refresh needs).

// The 7 ML agents in pipeline order. "name" must match the node names in build.py.
export const ML_AGENTS = [
  { name: "planner", label: "Planner", job: "Understands the task" },
  { name: "cleaner", label: "Cleaner", job: "Fixes missing values, drops junk columns" },
  { name: "eda", label: "EDA", job: "Finds patterns in the data" },
  { name: "feature_engineer", label: "Feature Engineer", job: "Encodes, scales, splits" },
  { name: "modeler", label: "Modeler", job: "Trains and compares models" },
  { name: "critic", label: "Critic", job: "Accepts the result or asks for a retry" },
  { name: "reporter", label: "Report Writer", job: "Writes the final report" },
];

// The 8 Data Prep agents. "name" must match the node names in app/prep/graph.py.
export const PREP_AGENTS = [
  { name: "loader", label: "Loader", job: "Reads CSV/Excel/JSON, finds the real header" },
  { name: "profiler", label: "Profiler", job: "Detects what each column really is" },
  { name: "request_reader", label: "Request Reader", job: "Understands your request with rules - 0 tokens" },
  { name: "llm_planner", label: "LLM Planner", job: "Gemini - only for complex requests, cached" },
  { name: "plan_checker", label: "Plan Checker", job: "Validates the plan against real columns" },
  { name: "column_fixer", label: "Column Fixer", job: "Phones, emails, dates, numbers, text" },
  { name: "row_filter", label: "Row Filter", job: "Filters, empty rows, duplicates, sort" },
  { name: "exporter", label: "Exporter", job: "Writes clean CSV + Excel" },
];
