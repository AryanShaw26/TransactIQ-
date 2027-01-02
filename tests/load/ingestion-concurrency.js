import http from 'k6/http';
import { sleep } from 'k6';
import { localGuard, INGEST_URL } from './lib/config.js';
import { normalPayload } from './lib/payloads.js';
import { checkIngest } from './lib/checks.js';

export const options = {
  scenarios: {
    concurrency: {
      executor: 'ramping-vus',
      startVUs: 5,
      stages: [
        { duration: '1m', target: 5 },
        { duration: '2m', target: 10 },
        { duration: '2m', target: 20 },
        { duration: '2m', target: 30 },
        { duration: '30s', target: 0 },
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
  sleep(0.5);
}
