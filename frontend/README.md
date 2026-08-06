# Billing Efficiency Review — React/Next.js Project

A working Next.js (App Router, TypeScript) implementation of the billing-cycle efficiency review prototype.

## Setup
```
npm install
npm run dev
```
Open http://localhost:3000

## Structure
- `app/layout.tsx`, `app/page.tsx` — Next.js entrypoints
- `components/BillingEfficiencyReview.tsx` — the entire flow (home → confirm dates → select sources → pull data → review anomalies → report), state-driven with React hooks
- `lib/data.ts` — demo data (meters, anomalies, chart data, history, scores)

All styling is inline (`style={{}}`) matching the original design — swap in your design system/CSS modules as needed. No external UI libraries required.
