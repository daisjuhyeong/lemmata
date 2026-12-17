/* S69: plant health in the garden (founder, 2026-12-17). Three signals that do not overlap:
     - Sunlight (the whole plant, about TIME): no change to the research for a week and the plant starts to dry out.
       Leaves pale and droop, the soil cracks, leaves fall; after four weeks it wilts. Any change (a run, a commit, new
       text) is sunlight and water again. A paper waiting on reviews rests instead of drying.
     - Staking (one branch, about MISSING SUPPORT): a claim with too little evidence gets a cane tied beside it, with a
       tag naming what would hold it up (an extra experiment, a citation). The cane comes out once the claim stands.
     - Pests and blight (one branch or leaf, about A RAISED PROBLEM): a reviewer comment that is not answered is a pest
       that bites the leaves where it lands; a failed Lemmata check is blight, yellow spotted leaves. Both heal when the
       item is resolved in Feedback, however busy or idle the project is.
   Data: r.health from the hub when it has it ({idle_days, last_change, resting, stakes:[{branch, need, text}],
   pests:[{branch, leaf?, kind:'review'|'check', text, from}]}); otherwise days are read from the newest care or sync. */

const DAY = 864e5;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const DRY_AFTER = 7, WILT_AFTER = 28;

export function healthOf(r, now) {
  const H = r.health || {};
  const t = now || Date.now();
  const last = H.last_change || (r.care && r.care[0] && r.care[0].time) || r.last_sync || null;
  const days = H.idle_days != null ? H.idle_days : last ? Math.max(0, Math.floor((t - Date.parse(last)) / DAY)) : 0;
  const sub = (r.submission || {}).state;
  const resting = H.resting != null ? !!H.resting : sub === 'submitted' || sub === 'accepted';
  const dry = resting || r.stage === 'seed' ? 0 : clamp((days - (DRY_AFTER - 1)) / (WILT_AFTER - DRY_AFTER + 1), 0, 1);
  const level = dry <= 0 ? 0 : days >= WILT_AFTER ? 3 : days >= 14 ? 2 : 1;
  return { days, last, resting, dry, level, word: ['', 'Thirsty', 'Drying out', 'Wilting'][level], stakes: H.stakes || [], pests: H.pests || [] };
}
