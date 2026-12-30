import React from "react";
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight } from "lucide-react";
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

export const CalendarWidget: React.FC<{
  year: number;
  month: number;
  monthData: CalendarMonthResponse | null;
  activeNotePath: string | null;
  onChangeMonth: (year: number, month: number) => void;
  onSelectDate: (dateIso: string) => void;
}> = ({ year, month, monthData, activeNotePath, onChangeMonth, onSelectDate }) => {
  const pulseMatrix = useMatrixPulseDispatch();
  const now = new Date();
  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(
    now.getDate()
  ).padStart(2, "0")}`;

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

      <div className="aim-cal-weekdays">
        {WEEKDAYS.map((wd) => (
          <span key={wd}>{wd}</span>
        ))}
      </div>

      <div className="aim-cal-grid">
        {cells.map((day, idx) => {
          if (day === null) {
            return <span key={`pad-${idx}`} className="aim-cal-pad" />;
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
    </div>
  );
};
