import React from "react";
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight, Layers } from "lucide-react";
import { CalendarMonthResponse } from "../api/client";
import { useMatrixPulseDispatch } from "../theme/scramble";

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const WEEKDAYS = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];

function computeIsoWeekId(year: number, month1: number, day: number): { period: string; weekNum: number } {
  const dt = new Date(Date.UTC(year, month1 - 1, day));
  const dayNum = dt.getUTCDay() || 7;
  dt.setUTCDate(dt.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(dt.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil(((dt.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
  return {
    period: `${dt.getUTCFullYear()}-W${String(weekNo).padStart(2, "0")}`,
    weekNum: weekNo,
  };
}

export const CalendarWidget: React.FC<{
  year: number;
  month: number;
  monthData: CalendarMonthResponse | null;
  activeNotePath: string | null;
  onChangeMonth: (year: number, month: number) => void;
  onSelectDate: (dateIso: string) => void;
  onSelectWeekly?: (weekSpec: string) => void;
  onSelectMonthly?: (monthSpec: string) => void;
}> = ({
  year,
  month,
  monthData,
  activeNotePath,
  onChangeMonth,
  onSelectDate,
  onSelectWeekly,
  onSelectMonthly,
}) => {
  const pulseMatrix = useMatrixPulseDispatch();
  const now = new Date();
  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(
    now.getDate()
  ).padStart(2, "0")}`;
  const currentIsoWeek = computeIsoWeekId(now.getFullYear(), now.getMonth() + 1, now.getDate());
  const viewedMonthSpec = `${year}-${String(month).padStart(2, "0")}`;

  const daysInMonth = monthData?.days_in_month ?? new Date(year, month, 0).getDate();
  const firstWeekday =
    monthData?.first_weekday_sun0 ?? new Date(year, month - 1, 1).getDay();

  const handlePrev = () => {
    pulseMatrix();
    if (month === 1) onChangeMonth(year - 1, 12);
    else onChangeMonth(year, month - 1);
  };

  const handleNext = () => {
    pulseMatrix();
    if (month === 12) onChangeMonth(year + 1, 1);
    else onChangeMonth(year, month + 1);
  };

  const handleToday = () => {
    pulseMatrix();
    onChangeMonth(now.getFullYear(), now.getMonth() + 1);
    onSelectDate(todayIso);
  };

  const cells: Array<number | null> = [];
  for (let i = 0; i < firstWeekday; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);
  while (cells.length % 7 !== 0) cells.push(null);

  const weekRows: Array<Array<number | null>> = [];
  for (let i = 0; i < cells.length; i += 7) {
    weekRows.push(cells.slice(i, i + 7));
  }

  const weekMetaMap = new Map(
    (monthData?.weeks ?? []).map((wk) => [wk.period, wk])
  );
  const monthlyExists = Boolean(monthData?.monthly_note?.exists);
  const isMonthlySelected = Boolean(
    activeNotePath &&
      (monthData?.monthly_note?.path === activeNotePath ||
        activeNotePath.endsWith(`/${viewedMonthSpec}.md`) ||
        activeNotePath === `${viewedMonthSpec}.md`)
  );

  return (
    <div className="aim-calendar-card" aria-label="Daily Notes Calendar">
      <div className="aim-cal-header">
        <div className="aim-cal-title">
          <CalendarIcon size={13} />
          <span>
            {MONTH_NAMES[month - 1]} {year}
          </span>
        </div>
        <div className="aim-cal-nav">
          <button type="button" className="aim-icon-btn" onClick={handlePrev} title="Previous Month">
            <ChevronLeft size={14} />
          </button>
          <button type="button" className="aim-cal-today-btn" onClick={handleToday}>
            Today
          </button>
          <button type="button" className="aim-icon-btn" onClick={handleNext} title="Next Month">
            <ChevronRight size={14} />
          </button>
        </div>
      </div>

      {/* Periodic Notes Quick Rollup Strip (Weekly & Monthly) */}
      {(onSelectWeekly || onSelectMonthly) && (
        <div
          style={{
            display: "flex",
            gap: 5,
            marginBottom: 7,
            flexWrap: "wrap",
          }}
        >
          {onSelectWeekly && (
            <button
              type="button"
              className={`aim-tag-pill ${
                activeNotePath?.endsWith(`${currentIsoWeek.period}.md`) ? "active" : ""
              }`}
              style={{ flex: 1, justifyContent: "center", display: "inline-flex", alignItems: "center", gap: 4 }}
              title={`Open or generate ISO Weekly Rollup (${currentIsoWeek.period})`}
              data-testid="cal-this-week-rollup-btn"
              onClick={() => {
                pulseMatrix();
                onSelectWeekly(currentIsoWeek.period);
              }}
            >
              <Layers size={10} />
              <span>WEEK W{String(currentIsoWeek.weekNum).padStart(2, "0")}</span>
            </button>
          )}
          {onSelectMonthly && (
            <button
              type="button"
              className={`aim-tag-pill ${isMonthlySelected ? "active" : ""}`}
              style={{ flex: 1, justifyContent: "center", display: "inline-flex", alignItems: "center", gap: 4 }}
              title={`Open or generate ${MONTH_NAMES[month - 1]} ${year} Monthly Rollup (${viewedMonthSpec}.md)`}
              data-testid="cal-month-rollup-btn"
              onClick={() => {
                pulseMatrix();
                onSelectMonthly(viewedMonthSpec);
              }}
            >
              <Layers size={10} />
              <span>
                {MONTH_NAMES[month - 1].slice(0, 3).toUpperCase()} ROLLUP
                {monthlyExists ? " •" : ""}
              </span>
            </button>
          )}
        </div>
      )}

      <div
        className="aim-cal-weekdays"
        style={onSelectWeekly ? { gridTemplateColumns: "30px repeat(7, 1fr)" } : undefined}
      >
        {onSelectWeekly && <span style={{ opacity: 0.55, fontSize: 9.5 }}>WK</span>}
        {WEEKDAYS.map((wd) => (
          <span key={wd}>{wd}</span>
        ))}
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {weekRows.map((row, rIdx) => {
          // On a Sunday-first grid, Mon..Sat (indices 1..6) all share one ISO-8601 week; Sunday (index 0) is fallback only if alone.
          const sampleDay =
            row.slice(1).find((d): d is number => d !== null) ??
            (row[0] !== null ? row[0] : 1);
          const rowIsoWeek = computeIsoWeekId(year, month, sampleDay);
          const wkMeta = weekMetaMap.get(rowIsoWeek.period);
          const isWkSelected = Boolean(
            activeNotePath &&
              (wkMeta?.path === activeNotePath ||
                activeNotePath.endsWith(`/${rowIsoWeek.period}.md`) ||
                activeNotePath === `${rowIsoWeek.period}.md`)
          );

          return (
            <div
              key={`wkrow-${rIdx}`}
              className="aim-cal-grid"
              style={onSelectWeekly ? { gridTemplateColumns: "30px repeat(7, 1fr)" } : undefined}
            >
              {onSelectWeekly && (
                <button
                  type="button"
                  data-testid={`cal-week-btn-${rowIsoWeek.period}`}
                  onClick={() => {
                    pulseMatrix();
                    onSelectWeekly(rowIsoWeek.period);
                  }}
                  title={`Weekly Rollup ${rowIsoWeek.period}${wkMeta?.exists ? " (exists)" : ""}`}
                  className={`aim-cal-day ${isWkSelected ? "aim-cal-day-selected" : ""}`}
                  style={{
                    fontSize: 9.5,
                    fontFamily: "var(--aim-font-mono)",
                    opacity: wkMeta?.exists || isWkSelected ? 1 : 0.65,
                    padding: 0,
                  }}
                >
                  <span>W{String(rowIsoWeek.weekNum).padStart(2, "0")}</span>
                  {wkMeta?.exists && <span className="aim-cal-dot aim-cal-dot-done" />}
                </button>
              )}

              {row.map((day, idx) => {
                if (day === null) {
                  return <span key={`pad-${rIdx}-${idx}`} className="aim-cal-pad" />;
                }
                const iso = `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
                const info = monthData?.days?.[iso];
                const isToday = iso === todayIso;
                const dailyFolder = (monthData?.daily_folder ?? "").replace(/^\/+|\/+$/g, "");
                const expectedDailyPath =
                  dailyFolder && dailyFolder !== "." ? `${dailyFolder}/${iso}.md` : `${iso}.md`;
                const isSelected = Boolean(
                  activeNotePath &&
                    (info?.path === activeNotePath ||
                      activeNotePath === expectedDailyPath ||
                      (!monthData && activeNotePath === `${iso}.md`))
                );

                return (
                  <button
                    key={iso}
                    type="button"
                    onClick={() => {
                      pulseMatrix();
                      onSelectDate(iso);
                    }}
                    title={
                      info
                        ? `${iso} (${info.completed_tasks}/${info.total_tasks} tasks)`
                        : `Create Daily Note ${iso}.md`
                    }
                    className={[
                      "aim-cal-day",
                      isToday ? "aim-cal-day-today" : "",
                      isSelected ? "aim-cal-day-selected" : "",
                      info ? "aim-cal-day-has-note" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                  >
                    <span>{day}</span>
                    {info && (
                      <span
                        className={`aim-cal-dot ${
                          info.total_tasks > 0 && info.completed_tasks === info.total_tasks
                            ? "aim-cal-dot-done"
                            : ""
                        }`}
                      />
                    )}
                  </button>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
};
