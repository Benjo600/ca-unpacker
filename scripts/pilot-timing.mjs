// Offline calculation for the anonymized first-CA-firm scorecard. No I/O.
function measurePilotTiming(manual, app) {
  const acceptedEffort = (run) => {
    if (run?.accepted !== true) return null;
    const { preparerMinutes, reviewerMinutes } = run;
    if (![preparerMinutes, reviewerMinutes].every(n => Number.isFinite(n) && n >= 0)) return null;
    const total = preparerMinutes + reviewerMinutes;
    return Number.isFinite(total) && total > 0 ? total : null;
  };
  const manualMinutes = acceptedEffort(manual);
  const appMinutes = acceptedEffort(app);
  if (manualMinutes === null || appMinutes === null) return null;
  const savedMinutes = manualMinutes - appMinutes;
  const percentSaved = savedMinutes / manualMinutes * 100;
  if (!Number.isFinite(percentSaved)) return null;
  return { manualMinutes, appMinutes, savedMinutes, percentSaved };
}
export { measurePilotTiming };
