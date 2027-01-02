import http from 'k6/http';
import { localGuard, INGEST_URL } from './lib/config.js';
import { normalPayload } from './lib/payloads.js';
import { checkIngest } from './lib/checks.js';

export const options = {
  scenarios: {
    arrival: {
      executor: 'ramping-arrival-rate',
      startRate: 5,
      timeUnit: '1s',
      preAllocatedVUs: 10,
      maxVUs: 40,
      stages: [
        { target: 5, duration: '1m' },
        { target: 10, duration: '2m' },
        { target: 20, duration: '2m' },
        { target: 30, duration: '2m' },
        { target: 0, duration: '30s' },
      ],
    },
  },
  thresholds: {
    ingest_failure: ['rate<0.01'],
  },
};

export function setup() {
  localGuard();
}

export default function () {
  const payload = normalPayload(__ENV.RUN_ID, __VU, __ITER);
  const response = http.post(`${INGEST_URL}/v1/transactions`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json', 'X-API-Key': __ENV.API_KEY },
  });
  checkIngest(response);
}
