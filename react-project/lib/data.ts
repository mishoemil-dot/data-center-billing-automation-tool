export const STEP_COUNT = 6;

export const METER_GROUPS_DEF = [
  { hall: 'Data Hall A', meters: [
    { id: 'em04', label: 'Electric meter EM-04', type: 'Electric' },
    { id: 'pduA1', label: 'PDU A1', type: 'Equipment' },
    { id: 'pduA2', label: 'PDU A2', type: 'Equipment' },
    { id: 'upsA1', label: 'UPS A1', type: 'Equipment' },
  ]},
  { hall: 'Data Hall B', meters: [
    { id: 'em05', label: 'Electric meter EM-05', type: 'Electric' },
    { id: 'pduB1', label: 'PDU B1', type: 'Equipment' },
    { id: 'pduB2', label: 'PDU B2', type: 'Equipment' },
    { id: 'upsB1', label: 'UPS B1', type: 'Equipment' },
  ]},
  { hall: 'Utility & Plant', meters: [
    { id: 'wm02', label: 'Water meter WM-02', type: 'Water' },
    { id: 'gm01', label: 'Gas meter GM-01', type: 'Gas' },
  ]},
];

export const TYPE_COLOR: Record<string, string> = {
  Electric: 'oklch(0.55 0.15 250)',
  Water: 'oklch(0.55 0.13 220)',
  Gas: 'oklch(0.6 0.13 50)',
  Equipment: 'oklch(0.5 0.02 250)',
};

export const ANOMALY_DEFS = [
  { id: 'a1', tag: 'Missing data', title: 'Missing water reading', detail: 'No reading logged for Jun 14 — value interpolated from adjacent days (Jun 13: 18,240 gal, Jun 15: 18,310 gal).' },
  { id: 'a2', tag: 'Spike', title: 'Electricity spike', detail: 'Jun 22 draw hit 612 kWh, 38% above the daily average of 443 kWh. Coincides with a CRAC-2 restart in the equipment logs.' },
  { id: 'a3', tag: 'Unit/time mismatch', title: 'Gas meter timestamp offset', detail: 'Gas readings were logged on a UTC clock, one hour behind the electric and water meters. Timestamps were shifted to match before totals were calculated.' },
];

export const CHART_RAW: (number | null)[] = [418,432,405,441,455,398,462,470,451,439,447,412,null,458,463,449,471,440,455,461,478,612,452,447,439,458,462,449,455,461];

export const HISTORY_ROWS = [
  { month: 'Jan 2026', kwh: '129,400', gal: '545,000', therms: '3,120', cost: '$21,720', pue: '1.49', wue: '1.24', cue: '0.392', pueVal: 1.49 },
  { month: 'Feb 2026', kwh: '118,200', gal: '501,000', therms: '2,890', cost: '$19,910', pue: '1.48', wue: '1.23', cue: '0.388', pueVal: 1.48 },
  { month: 'Mar 2026', kwh: '131,800', gal: '560,200', therms: '3,050', cost: '$21,980', pue: '1.47', wue: '1.22', cue: '0.384', pueVal: 1.47 },
  { month: 'Apr 2026', kwh: '126,500', gal: '538,900', therms: '2,975', cost: '$21,160', pue: '1.46', wue: '1.20', cue: '0.378', pueVal: 1.46 },
  { month: 'May 2026', kwh: '133,900', gal: '571,400', therms: '3,140', cost: '$22,400', pue: '1.44', wue: '1.19', cue: '0.372', pueVal: 1.44 },
  { month: 'Jun 2026', kwh: '138,700', gal: '586,900', therms: '3,210', cost: '$23,110', pue: '1.42', wue: '1.18', cue: '0.361', pueVal: 1.42 },
];

export const PAST_REPORTS = [
  { month: 'May 2026', pue: '1.44', wue: '1.19', cue: '0.372' },
  { month: 'April 2026', pue: '1.46', wue: '1.20', cue: '0.378' },
  { month: 'March 2026', pue: '1.47', wue: '1.22', cue: '0.384' },
];

export const SCORE_CARDS = [
  { label: 'PUE — Power Usage Effectiveness', value: '1.42', delta: '▼ 0.02 vs May', compliant: true, complianceLabel: 'Meets EPA ENERGY STAR benchmark (≤ 1.50)' },
  { label: 'WUE — Water Usage Effectiveness', value: '1.18 L/kWh', delta: '▼ 0.01 vs May', compliant: true, complianceLabel: 'Meets EPA WaterSense benchmark (≤ 1.90 L/kWh)' },
  { label: 'CUE — Carbon Usage Effectiveness', value: '0.361 kgCO₂e/kWh', delta: '▼ 0.011 vs May', compliant: true, complianceLabel: 'Within EEA carbon intensity guidance (≤ 0.50 kgCO₂e/kWh)' },
];
