import http from 'k6/http';
import { sleep } from 'k6';
import { localGuard, login, BASE_URL, INGEST_URL } from './lib/config.js';
import { normalPayload } from './lib/payloads.js';
import { checkIngest } from './lib/checks.js';

export const options = {
  vus: 1,
  duration: '30s',
  thresholds: {
    ingest_failure: ['rate<0.01'],
    http_req_duration: ['p(95)<500', 'p(99)<1000'],
  },
};

export function setup() {
  localGuard();
  const health = http.get(`${BASE_URL}/health`);
  if (health.status !== 200) throw new Error('API health failed');
  return { token: login() };
}

export default function (data) {
  const payload = normalPayload(__ENV.RUN_ID, __VU, __ITER);
  const response = http.post(`${INGEST_URL}/v1/transactions`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json', 'X-API-Key': __ENV.API_KEY },
  });
  checkIngest(response);
  if (response.status === 202) {
    const txns = response.json('txn_ids');
    if (txns && txns.length === 1) {
      const retrieval = http.get(`${BASE_URL}/v1/transactions/${txns[0]}`, {
        headers: { Authorization: `Bearer ${data.token}` },
      });
      if (retrieval.status !== 200) {
        for (let i = 0; i < 8; i++) {
          sleep(0.25);
          const retry = http.get(`${BASE_URL}/v1/transactions/${txns[0]}`, {
            headers: { Authorization: `Bearer ${data.token}` },
          });
          if (retry.status === 200) break;
        }
      }
    }
  }
  sleep(1);
}
