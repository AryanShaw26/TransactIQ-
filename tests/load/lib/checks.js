import { check } from 'k6';
import { Counter, Rate } from 'k6/metrics';

export const ingestAccepted = new Counter('ingest_accepted');
export const ingestRejected = new Counter('ingest_rejected');
export const ingestUnexpected = new Counter('ingest_unexpected');
export const ingestFailureRate = new Rate('ingest_failure');

export function checkIngest(response) {
  const accepted = response.status === 202;
  const validShape = accepted && response.json('accepted') === 1;
  ingestAccepted.add(accepted ? 1 : 0);
  ingestRejected.add(response.status >= 400 && response.status < 500 ? 1 : 0);
  ingestUnexpected.add(response.status >= 500 || (response.status !== 202 && response.status < 400) ? 1 : 0);
  ingestFailureRate.add(!accepted);
  return check(response, {
    'ingest status is 202': () => accepted,
    'ingest shape accepted=1': () => validShape,
  });
}
