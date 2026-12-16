// Fictional rollout cases for product review only. Not imported by the app.
import test from 'node:test';
import assert from 'node:assert/strict';

function availableForReview(record, now) {
  return record?.approval === 'approved'
    && typeof record.version === 'string' && /^fixture-v[1-9][0-9]*$/.test(record.version)
    && typeof record.digest === 'string' && /^[a-f0-9]{64}$/.test(record.digest)
    && Number.isSafeInteger(record.effectiveAt) && record.effectiveAt > 0
    && Number.isSafeInteger(now) && record.effectiveAt <= now;
}

function alreadyAccepted(record, event, actor, now) {
  return availableForReview(record, now)
    && event?.action === 'accept-terms'
    && event.version === record.version && event.digest === record.digest
    && Number.isSafeInteger(event.recordedAt)
    && event.recordedAt >= record.effectiveAt && event.recordedAt <= now
    && event.account === actor.account && event.firm === actor.firm;
}

const now = 200;
const approved = { approval:'approved', version:'fixture-v1', digest:'a'.repeat(64), effectiveAt:100 };
const actor = { account:'fake-operator-a', firm:'fake-firm-a' };
const event = { action:'accept-terms', version:approved.version, digest:approved.digest, recordedAt:150, ...actor };

test('no approved Terms is not an activation signal', () => {
  for (const r of [null, {...approved, approval:'draft'}, {...approved, approval:'revoked'}])
    assert.equal(availableForReview(r, now), false);
});
test('future or incomplete approval is not ready', () => {
  for (const r of [{...approved, effectiveAt:201}, {...approved, effectiveAt:null}, {...approved, digest:'invalid'}, {...approved, version:' '}])
    assert.equal(availableForReview(r, now), false);
  assert.equal(availableForReview(approved, now), true);
});
test('new account has no recorded acceptance', () => {
  assert.equal(alreadyAccepted(approved, null, actor, now), false);
});
test('exact version, digest, actor and time count in the fixture', () => {
  assert.equal(alreadyAccepted(approved, event, actor, now), true);
});
test('a version bump or changed bytes does not reuse old evidence', () => {
  assert.equal(alreadyAccepted({...approved, version:'fixture-v2'}, event, actor, now), false);
  assert.equal(alreadyAccepted({...approved, digest:'b'.repeat(64)}, event, actor, now), false);
});
test('another actor/firm or invalid record time does not count', () => {
  for (const e of [{...event,account:'fake-operator-b'}, {...event,firm:'fake-firm-b'}, {...event,recordedAt:99}, {...event,recordedAt:201}])
    assert.equal(alreadyAccepted(approved, e, actor, now), false);
});
test('privacy acknowledgement and optional assistance are not Terms acceptance', () => {
  for (const action of ['acknowledge-privacy', 'enable-online-help'])
    assert.equal(alreadyAccepted(approved, {...event, action}, actor, now), false);
});
