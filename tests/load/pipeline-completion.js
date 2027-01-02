import http from 'k6/http';
import { sleep } from 'k6';
import { Trend, Counter } from 'k6/metrics';
import { localGuard, login, INGEST_URL, BASE_URL } from './lib/config.js';
import { normalPayload } from './lib/payloads.js';
import { checkIngest } from './lib/checks.js';

const completionTime = new Trend('pipeline_completion_time');
const completed = new Counter('pipeline_completed');
const timeout = new Counter('pipeline_timeout');
const missing = new Counter('pipeline_missing');

export const options = {
  scenarios: {
    pipeline: {
      executor: 'shared-iterations',
      vus: 5,
      iterations: 30,
      maxDuration: '5m',
    },
  },
  thresholds: {
    ingest_failure: ['rate<0.01'],
  },
};

export function setup() {
  localGuard();
  return { token: login() };
}

export default function (data) {
  const payload = normalPayload(__ENV.RUN_ID, __VU, __ITER);
  const submittedAt = Date.now();
  const response = http.post(`${INGEST_URL}/v1/transactions`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json', 'X-API-Key': __ENV.API_KEY },
  });
  checkIngest(response);
  if (response.status !== 202) return;

  const txnIds = response.json('txn_ids');
  if (!txnIds || txnIds.length !== 1) {
    missing.add(1);
    return;
  }
  const txnId = txnIds[0];
  for (let i = 0; i < 40; i++) {
    const retrieval = http.get(`${BASE_URL}/v1/transactions/${txnId}`, {
      headers: { Authorization: `Bearer ${data.token}` },
      timeout: '3s',
    });
    if (retrieval.status === 200) {
      const row = retrieval.json();
      if (row.model_version === 'rules-only' && row.decision) {
        completed.add(1);
        completionTime.add(Date.now() - submittedAt);
        return;
      }
    } else if (retrieval.status !== 404) {
      missing.add(1);
    }
    const delay = i < 10 ? 0.25 : i < 20 ? 0.5 : 1;
    sleep(delay);
  }
  timeout.add(1);
}
