"use client";

// Single entry point for every recharts-backed chart on the dashboard.
//
// All four are lazily loaded, and all four `dynamic()` calls in the page point
// at *this* module rather than at the individual files. recharts is the bulk of
// the weight and is shared by all of them, so four separate chunks bought
// almost nothing over one — while costing four compile units on every route
// transition, which is measurable on a slow dev server.
export { QuestionsAreaChart } from "./questions-area-chart";
export { ResponseTimeChart } from "./response-time-chart";
export { RetrievalSuccessChart } from "./retrieval-success-chart";
export { ActivityDonutChart } from "./activity-donut-chart";
