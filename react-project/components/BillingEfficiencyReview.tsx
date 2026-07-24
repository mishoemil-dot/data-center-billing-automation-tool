'use client';
import { useEffect, useRef, useState } from 'react';
import {
  STEP_COUNT, METER_GROUPS_DEF, TYPE_COLOR, ANOMALY_DEFS,
  CHART_RAW, HISTORY_ROWS, PAST_REPORTS, SCORE_CARDS,
} from '@/lib/data';

type Screen = 'home' | 'dates' | 'sources' | 'pulling' | 'review' | 'report';

const STEPPER_ORDER: Screen[] = ['dates', 'sources', 'pulling', 'review', 'report'];
const STEPPER_LABELS: Record<string, string> = {
  dates: 'Confirm dates', sources: 'Select sources', pulling: 'Pull data', review: 'Review', report: 'Report',
};

export default function BillingEfficiencyReview() {
  const [screen, setScreen] = useState<Screen>('home');
  const [startDate, setStartDate] = useState('2026-06-01');
  const [endDate, setEndDate] = useState('2026-06-30');
  const [pullStep, setPullStep] = useState(0);
  const [notes, setNotes] = useState<Record<string, string>>({ a1: '', a2: '', a3: '' });
  const [meters, setMeters] = useState<Record<string, boolean>>({
    em04: true, pduA1: true, pduA2: true, upsA1: true,
    em05: true, pduB1: true, pduB2: true, upsB1: true,
    wm02: true, gm01: true,
  });
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => { if (timerRef.current) clearTimeout(timerRef.current); }, []);

  const toggleMeter = (id: string) => setMeters((m) => ({ ...m, [id]: !m[id] }));
  const setNote = (id: string, value: string) => setNotes((n) => ({ ...n, [id]: value }));

  const startPulling = () => {
    setScreen('pulling');
    setPullStep(0);
    const delay = 900;
    const tick = (step: number) => {
      timerRef.current = setTimeout(() => {
        const next = step + 1;
        setPullStep(next);
        if (next < STEP_COUNT) tick(next);
        else timerRef.current = setTimeout(() => setScreen('review'), delay);
      }, delay);
    };
    tick(0);
  };

  const allMeterIds = METER_GROUPS_DEF.flatMap((g) => g.meters.map((m) => m.id));
  const includedCount = allMeterIds.filter((id) => meters[id]).length;
  const excludedMeters = METER_GROUPS_DEF.flatMap((g) => g.meters).filter((m) => !meters[m.id]);
  const excludedNote = excludedMeters.length
    ? 'Excluded from this pull: ' + excludedMeters.map((m) => m.label).join(', ')
    : '';

  const electricExcluded = !meters.em04 && !meters.em05;
  const waterExcluded = !meters.wm02;
  const gasExcluded = !meters.gm01;
  const equipIds = ['pduA1', 'pduA2', 'upsA1', 'pduB1', 'pduB2', 'upsB1'];
  const equipIncluded = equipIds.filter((id) => meters[id]).length;
  const equipExcluded = equipIncluded === 0;

  const stepDefs = [
    { label: 'Connecting to electric meter' + (electricExcluded ? ' — skipped, excluded' : ''), skipped: electricExcluded },
    { label: 'Connecting to water meter' + (waterExcluded ? ' — skipped, excluded' : ''), skipped: waterExcluded },
    { label: 'Connecting to gas meter' + (gasExcluded ? ' — skipped, excluded' : ''), skipped: gasExcluded },
    { label: equipExcluded ? 'Pulling equipment power logs — skipped, excluded' : `Pulling equipment power logs (${equipIncluded} of ${equipIds.length} devices)`, skipped: equipExcluded },
    { label: 'Aligning timestamps & normalizing units', skipped: false },
    { label: 'Scanning for anomalies', skipped: false },
  ];
  const progressPct = Math.round((pullStep / STEP_COUNT) * 100);

  const notesFilled = ANOMALY_DEFS.filter((a) => notes[a.id]?.trim()).length;
  const confirmDisabled = notesFilled < ANOMALY_DEFS.length;

  const max = 612;
  const chartBars = CHART_RAW.map((v, i) => {
    const day = i + 1;
    const isGap = v === null;
    const isSpike = v === 612;
    const val = isGap ? 430 : (v as number);
    return {
      pct: Math.round((val / max) * 100),
      color: isSpike ? 'oklch(0.68 0.15 70)' : isGap ? 'oklch(0.9 0.006 250)' : 'oklch(0.6 0.09 250)',
      border: isGap ? '1px dashed oklch(0.65 0.015 250)' : 'none',
      title: `Jun ${day}: ${isGap ? '~' + val + ' kWh (interpolated)' : val + ' kWh'}`,
    };
  });

  const pueVals = HISTORY_ROWS.map((r) => r.pueVal);
  const pMin = Math.min(...pueVals), pMax = Math.max(...pueVals);
  const chartW = 560, chartH = 90, padX = 8, padY = 12;
  const pueDots = HISTORY_ROWS.map((r, i) => {
    const x = padX + (i / (HISTORY_ROWS.length - 1)) * (chartW - padX * 2);
    const y = pMax === pMin ? chartH / 2 : padY + ((pMax - r.pueVal) / (pMax - pMin)) * (chartH - padY * 2);
    return { x, y, label: `${r.month}: PUE ${r.pue}` };
  });
  const puePolyline = pueDots.map((d) => `${d.x},${d.y}`).join(' ');

  const currentIdx = STEPPER_ORDER.indexOf(screen as any);

  const page: React.CSSProperties = {
    minHeight: '100vh', background: 'oklch(0.985 0.004 250)',
    fontFamily: "'Helvetica Neue',Helvetica,Arial,sans-serif", color: 'oklch(0.24 0.02 250)',
  };
  const card: React.CSSProperties = {
    background: 'oklch(1 0 0)', border: '1px solid oklch(0.9 0.006 250)', borderRadius: 14,
  };
  const primaryBtn: React.CSSProperties = {
    background: 'oklch(0.55 0.15 250)', color: 'white', border: 'none', padding: '13px 26px',
    borderRadius: 9, fontSize: 15, fontWeight: 600, cursor: 'pointer',
  };
  const backLink: React.CSSProperties = { fontSize: 14, color: 'oklch(0.5 0.015 250)', cursor: 'pointer', textDecoration: 'none' };
  const inputStyle: React.CSSProperties = {
    width: '100%', boxSizing: 'border-box', padding: '12px 14px', border: '1px solid oklch(0.85 0.008 250)',
    borderRadius: 8, fontSize: 15, color: 'oklch(0.24 0.02 250)',
  };

  if (screen === 'home') {
    return (
      <div style={page}>
        <div style={{ maxWidth: 1040, margin: '0 auto', padding: '56px 32px 80px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: 44 }}>
            <div>
              <div style={{ fontSize: 13, letterSpacing: '0.06em', textTransform: 'uppercase', color: 'oklch(0.5 0.015 250)', marginBottom: 8 }}>Northgate Data Center</div>
              <div style={{ fontSize: 30, fontWeight: 600, letterSpacing: '-0.01em' }}>Utility &amp; Efficiency Reporting</div>
            </div>
            <div style={{ fontSize: 13, color: 'oklch(0.5 0.015 250)' }}>Engineer: J. Okafor</div>
          </div>

          <div style={{ ...card, padding: 32, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 24, boxShadow: '0 1px 2px oklch(0.2 0.02 250 / 0.04)' }}>
            <div>
              <div style={{ fontSize: 12, fontWeight: 600, letterSpacing: '0.05em', textTransform: 'uppercase', color: 'oklch(0.55 0.15 250)', marginBottom: 10 }}>Next billing cycle detected</div>
              <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>June 1 – June 30, 2026</div>
              <div style={{ fontSize: 14, color: 'oklch(0.5 0.015 250)' }}>Electric, water &amp; gas meters closed. Equipment logs are ready to pull.</div>
            </div>
            <button onClick={() => setScreen('dates')} style={primaryBtn}>Start June review →</button>
          </div>

          <div style={{ marginTop: 48 }}>
            <div style={{ fontSize: 13, fontWeight: 600, letterSpacing: '0.05em', textTransform: 'uppercase', color: 'oklch(0.5 0.015 250)', marginBottom: 16 }}>Past reports</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 1, background: 'oklch(0.9 0.006 250)', border: '1px solid oklch(0.9 0.006 250)', borderRadius: 12, overflow: 'hidden' }}>
              {PAST_REPORTS.map((rep) => (
                <div key={rep.month} style={{ background: 'oklch(1 0 0)', padding: '18px 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                    <div style={{ fontSize: 15, fontWeight: 600, width: 110 }}>{rep.month}</div>
                    <div style={{ fontSize: 13, color: 'oklch(0.5 0.015 250)' }}>PUE {rep.pue} · WUE {rep.wue} · CUE {rep.cue}</div>
                  </div>
                  <div style={{ fontSize: 12, fontWeight: 600, color: 'oklch(0.6 0.13 150)', background: 'oklch(0.96 0.03 150)', padding: '5px 12px', borderRadius: 20 }}>Completed</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={page}>
      <div style={{ maxWidth: 920, margin: '0 auto', padding: '40px 32px 80px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 40 }}>
          {STEPPER_ORDER.map((key, i) => {
            const done = i < currentIdx, active = i === currentIdx;
            return (
              <div key={key} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <div style={{
                    width: 22, height: 22, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: 12, fontWeight: 700,
                    background: done ? 'oklch(0.55 0.15 250)' : active ? 'oklch(0.93 0.03 250)' : 'oklch(0.96 0.006 250)',
                    color: done ? 'white' : active ? 'oklch(0.45 0.15 250)' : 'oklch(0.6 0.015 250)',
                    border: `1.5px solid ${done ? 'oklch(0.55 0.15 250)' : active ? 'oklch(0.55 0.15 250)' : 'oklch(0.85 0.008 250)'}`,
                  }}>{done ? '✓' : i + 1}</div>
                  <div style={{ fontSize: 14, fontWeight: active ? 600 : 500, color: active ? 'oklch(0.24 0.02 250)' : done ? 'oklch(0.4 0.02 250)' : 'oklch(0.6 0.015 250)' }}>{STEPPER_LABELS[key]}</div>
                </div>
                {i < STEPPER_ORDER.length - 1 && <div style={{ width: 32, height: 1, background: 'oklch(0.88 0.006 250)' }} />}
              </div>
            );
          })}
        </div>

        {screen === 'dates' && (
          <div style={{ ...card, padding: 36 }}>
            <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 8 }}>Confirm billing cycle</div>
            <div style={{ fontSize: 14, color: 'oklch(0.5 0.015 250)', marginBottom: 28 }}>We&apos;ll pull utility bills and equipment power logs for this exact range and reconcile them automatically.</div>
            <div style={{ display: 'flex', gap: 24, marginBottom: 12 }}>
              <div style={{ flex: 1 }}>
                <label style={{ display: 'block', fontSize: 12, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 8 }}>Start date</label>
                <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} style={inputStyle} />
              </div>
              <div style={{ flex: 1 }}>
                <label style={{ display: 'block', fontSize: 12, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 8 }}>End date</label>
                <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} style={inputStyle} />
              </div>
            </div>
            <div style={{ fontSize: 13, color: 'oklch(0.55 0.015 250)', marginBottom: 28 }}>Detected from your last closed meter cycle — adjust if this billing period differs.</div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <a onClick={() => setScreen('home')} style={backLink}>← Back</a>
              <button onClick={() => setScreen('sources')} style={primaryBtn}>Pull &amp; combine data →</button>
            </div>
          </div>
        )}

        {screen === 'sources' && (
          <div style={{ ...card, padding: 36 }}>
            <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 8 }}>Confirm data sources</div>
            <div style={{ fontSize: 14, color: 'oklch(0.5 0.015 250)', marginBottom: 24 }}>All meters are included by default. Uncheck any that are down for maintenance or otherwise unavailable this cycle.</div>
            <div style={{ display: 'flex', gap: 16, marginBottom: 28, flexWrap: 'wrap' }}>
              {METER_GROUPS_DEF.map((group) => (
                <div key={group.hall} style={{ flex: 1, minWidth: 220, border: '1.5px dashed oklch(0.85 0.008 250)', borderRadius: 12, padding: 16, background: 'oklch(0.98 0.004 250)' }}>
                  <div style={{ fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 12 }}>{group.hall}</div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {group.meters.map((m) => (
                      <label key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 10, background: 'oklch(1 0 0)', border: '1px solid oklch(0.9 0.006 250)', borderRadius: 9, padding: '10px 12px', cursor: 'pointer' }}>
                        <input type="checkbox" checked={meters[m.id]} onChange={() => toggleMeter(m.id)} style={{ width: 16, height: 16, accentColor: 'oklch(0.55 0.15 250)', flexShrink: 0 }} />
                        <div style={{ width: 8, height: 8, borderRadius: '50%', background: TYPE_COLOR[m.type], flexShrink: 0 }} />
                        <div style={{ fontSize: 13, fontWeight: 500 }}>{m.label}</div>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div style={{ fontSize: 13, color: 'oklch(0.5 0.015 250)', marginBottom: 24 }}>{includedCount} of {allMeterIds.length} meters included</div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <a onClick={() => setScreen('dates')} style={backLink}>← Back</a>
              <button onClick={startPulling} style={primaryBtn}>Pull &amp; combine data →</button>
            </div>
          </div>
        )}

        {screen === 'pulling' && (
          <div style={{ ...card, padding: 40 }}>
            <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>Pulling &amp; combining data</div>
            <div style={{ fontSize: 14, color: 'oklch(0.5 0.015 250)', marginBottom: 8 }}>Sit tight — reconciling meters, equipment logs, timestamps and units.</div>
            {excludedNote && <div style={{ fontSize: 13, color: 'oklch(0.55 0.13 70)', marginBottom: 20 }}>{excludedNote}</div>}
            <div style={{ height: 6, background: 'oklch(0.93 0.006 250)', borderRadius: 4, overflow: 'hidden', margin: '20px 0 32px' }}>
              <div style={{ height: '100%', width: `${progressPct}%`, background: 'oklch(0.55 0.15 250)', borderRadius: 4, transition: 'width 0.5s ease' }} />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              {stepDefs.map((def, i) => {
                const done = i < pullStep && !def.skipped;
                const active = i === pullStep;
                return (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                    <div style={{
                      width: 22, height: 22, borderRadius: '50%', flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                      background: def.skipped ? 'oklch(0.96 0.006 250)' : done ? 'oklch(0.55 0.15 250)' : 'oklch(0.98 0.004 250)',
                      border: `1.5px solid ${def.skipped ? 'oklch(0.85 0.008 250)' : done ? 'oklch(0.55 0.15 250)' : active ? 'oklch(0.55 0.15 250)' : 'oklch(0.88 0.006 250)'}`,
                    }}>
                      {def.skipped && <span style={{ color: 'oklch(0.6 0.015 250)', fontSize: 12, fontWeight: 700 }}>–</span>}
                      {!def.skipped && done && <span style={{ color: 'white', fontSize: 12, fontWeight: 700 }}>✓</span>}
                      {!def.skipped && active && <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'oklch(0.55 0.15 250)' }} />}
                    </div>
                    <div style={{ fontSize: 15, fontWeight: done || active ? 600 : 500, color: def.skipped ? 'oklch(0.6 0.015 250)' : done || active ? 'oklch(0.24 0.02 250)' : 'oklch(0.65 0.015 250)' }}>{def.label}</div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {screen === 'review' && (
          <div>
            <div style={{ marginBottom: 24 }}>
              <div style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>3 things worth a second look</div>
              <div style={{ fontSize: 14, color: 'oklch(0.5 0.015 250)' }}>Everything else combined cleanly. Add a quick note for each — these get attached to the final report.</div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginBottom: 28 }}>
              {ANOMALY_DEFS.map((item) => (
                <div key={item.id} style={{ ...card, padding: 24 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                    <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase', color: 'oklch(0.55 0.13 70)', background: 'oklch(0.96 0.04 70)', padding: '4px 10px', borderRadius: 20 }}>{item.tag}</div>
                    <div style={{ fontSize: 16, fontWeight: 600 }}>{item.title}</div>
                  </div>
                  <div style={{ fontSize: 14, color: 'oklch(0.4 0.015 250)', lineHeight: 1.5, marginBottom: 16 }}>{item.detail}</div>
                  <label style={{ display: 'block', fontSize: 12, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 8 }}>Your note</label>
                  <textarea value={notes[item.id]} onChange={(e) => setNote(item.id, e.target.value)} placeholder="e.g. Sensor reset after maintenance" rows={2}
                    style={{ width: '100%', boxSizing: 'border-box', padding: '12px 14px', border: '1px solid oklch(0.85 0.008 250)', borderRadius: 8, fontSize: 14, fontFamily: 'inherit', resize: 'vertical', color: 'oklch(0.24 0.02 250)' }} />
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <a onClick={() => setScreen('dates')} style={backLink}>← Back</a>
              <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                <div style={{ fontSize: 13, color: 'oklch(0.5 0.015 250)' }}>{notesFilled} of {ANOMALY_DEFS.length} noted</div>
                <button onClick={() => !confirmDisabled && setScreen('report')} disabled={confirmDisabled}
                  style={{ ...primaryBtn, background: confirmDisabled ? 'oklch(0.85 0.01 250)' : 'oklch(0.55 0.15 250)', cursor: confirmDisabled ? 'not-allowed' : 'pointer' }}>
                  Confirm &amp; generate report →
                </button>
              </div>
            </div>
          </div>
        )}

        {screen === 'report' && (
          <div style={{ ...card, padding: 48, boxShadow: '0 1px 3px oklch(0.2 0.02 250 / 0.05)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', paddingBottom: 24, borderBottom: '1px solid oklch(0.9 0.006 250)', marginBottom: 28 }}>
              <div>
                <div style={{ fontSize: 12, fontWeight: 600, letterSpacing: '0.05em', textTransform: 'uppercase', color: 'oklch(0.55 0.15 250)', marginBottom: 6 }}>Northgate Data Center</div>
                <div style={{ fontSize: 12, color: 'oklch(0.6 0.015 250)', marginBottom: 14 }}>4750 Meridian Parkway, Building 3, Ashburn, VA 20147</div>
                <div style={{ fontSize: 24, fontWeight: 600 }}>Utility &amp; Efficiency Report</div>
                <div style={{ fontSize: 13, color: 'oklch(0.5 0.015 250)', marginTop: 8 }}>Billing cycle: June 1 – June 30, 2026 · Generated Jul 3, 2026</div>
              </div>
              <button onClick={() => window.print()} style={{ background: 'oklch(0.97 0.006 250)', border: '1px solid oklch(0.87 0.008 250)', color: 'oklch(0.3 0.02 250)', padding: '10px 18px', borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>Export PDF</button>
            </div>

            <div style={{ fontSize: 14, lineHeight: 1.6, color: 'oklch(0.32 0.015 250)', marginBottom: 32 }}>June closed with electricity, water and gas fully reconciled against equipment logs. Three items needed a manual look — a missing water reading, an electricity spike tied to a CRAC-2 restart, and a gas meter clock offset — all noted below. Overall efficiency continued its steady improvement this quarter.</div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 16, marginBottom: 36 }}>
              {SCORE_CARDS.map((score) => (
                <div key={score.label} style={{ background: 'oklch(0.98 0.004 250)', border: '1px solid oklch(0.9 0.006 250)', borderRadius: 12, padding: 20 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, letterSpacing: '0.04em', textTransform: 'uppercase', color: 'oklch(0.5 0.015 250)', marginBottom: 10 }}>{score.label}</div>
                  <div style={{ fontSize: 30, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>{score.value}</div>
                  <div style={{ fontSize: 13, color: 'oklch(0.55 0.13 150)', marginTop: 6 }}>{score.delta}</div>
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 11, fontWeight: 600, color: score.compliant ? 'oklch(0.5 0.13 150)' : 'oklch(0.55 0.13 70)', background: score.compliant ? 'oklch(0.96 0.03 150)' : 'oklch(0.96 0.04 70)', padding: '4px 9px', borderRadius: 20, marginTop: 12 }}>
                    <span>{score.compliant ? '✓' : '!'}</span><span>{score.complianceLabel}</span>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ marginBottom: 36 }}>
              <div style={{ fontSize: 13, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 14 }}>Daily electricity draw (kWh)</div>
              <div style={{ display: 'flex', alignItems: 'flex-end', gap: 3, height: 120, padding: '4px 0' }}>
                {chartBars.map((bar, i) => (
                  <div key={i} title={bar.title} style={{ flex: 1, height: '100%', display: 'flex', alignItems: 'flex-end' }}>
                    <div style={{ width: '100%', height: `${bar.pct}%`, background: bar.color, borderRadius: '2px 2px 0 0', border: bar.border }} />
                  </div>
                ))}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'oklch(0.55 0.015 250)', marginTop: 8 }}>
                <div>Jun 1</div><div>Jun 14 — reading missing (interpolated)</div><div>Jun 22 — spike</div><div>Jun 30</div>
              </div>
            </div>

            <div style={{ marginBottom: 36 }}>
              <div style={{ fontSize: 13, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 14 }}>PUE trend, last 6 cycles</div>
              <svg viewBox={`0 0 ${chartW} ${chartH}`} style={{ width: '100%', height: 90, overflow: 'visible' }}>
                <polyline points={puePolyline} fill="none" stroke="oklch(0.55 0.15 250)" strokeWidth={2} />
                {pueDots.map((dot, i) => (
                  <circle key={i} cx={dot.x} cy={dot.y} r={3.5} fill="oklch(0.55 0.15 250)"><title>{dot.label}</title></circle>
                ))}
              </svg>
            </div>

            <div style={{ marginBottom: 36 }}>
              <div style={{ fontSize: 13, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 14 }}>Past 6 months</div>
              <div style={{ border: '1px solid oklch(0.9 0.006 250)', borderRadius: 10, overflow: 'hidden' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr 0.9fr 0.7fr 0.7fr 0.7fr', background: 'oklch(0.97 0.006 250)', padding: '10px 16px', fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.03em', color: 'oklch(0.5 0.015 250)' }}>
                  <div>Month</div>
                  <div style={{ textAlign: 'center' }}>Electricity<div style={{ fontWeight: 500, textTransform: 'none', letterSpacing: 0, fontSize: 10, color: 'oklch(0.6 0.015 250)' }}>kWh</div></div>
                  <div style={{ textAlign: 'center' }}>Water<div style={{ fontWeight: 500, textTransform: 'none', letterSpacing: 0, fontSize: 10, color: 'oklch(0.6 0.015 250)' }}>gal</div></div>
                  <div style={{ textAlign: 'center' }}>Gas<div style={{ fontWeight: 500, textTransform: 'none', letterSpacing: 0, fontSize: 10, color: 'oklch(0.6 0.015 250)' }}>therms</div></div>
                  <div>Cost</div><div>PUE</div><div>WUE</div><div>CUE</div>
                </div>
                {HISTORY_ROWS.map((row) => (
                  <div key={row.month} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr 0.9fr 0.7fr 0.7fr 0.7fr', padding: '10px 16px', fontSize: 13, fontVariantNumeric: 'tabular-nums', borderTop: '1px solid oklch(0.93 0.006 250)' }}>
                    <div style={{ fontVariantNumeric: 'normal', fontWeight: 600 }}>{row.month}</div>
                    <div style={{ textAlign: 'center' }}>{row.kwh}</div>
                    <div style={{ textAlign: 'center' }}>{row.gal}</div>
                    <div style={{ textAlign: 'center' }}>{row.therms}</div>
                    <div style={{ fontWeight: 600 }}>{row.cost}</div><div>{row.pue}</div><div>{row.wue}</div><div>{row.cue}</div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div style={{ fontSize: 13, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'oklch(0.5 0.015 250)', marginBottom: 14 }}>Reviewed by J. Okafor</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {ANOMALY_DEFS.map((item) => (
                  <div key={item.id} style={{ borderLeft: '3px solid oklch(0.7 0.13 70)', padding: '4px 16px' }}>
                    <div style={{ fontSize: 14, fontWeight: 600 }}>{item.title}</div>
                    <div style={{ fontSize: 13, color: 'oklch(0.4 0.015 250)', fontStyle: 'italic', marginTop: 2 }}>&quot;{notes[item.id]?.trim() || 'No note added'}&quot;</div>
                  </div>
                ))}
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 40, paddingTop: 20, borderTop: '1px solid oklch(0.9 0.006 250)' }}>
              <div style={{ fontSize: 12, color: 'oklch(0.55 0.015 250)' }}>Prepared for director audit · Northgate Data Center</div>
              <a onClick={() => setScreen('home')} style={{ fontSize: 13, color: 'oklch(0.55 0.15 250)', cursor: 'pointer', textDecoration: 'none', fontWeight: 600 }}>Back to home →</a>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
