import http from 'k6/http';
import { sleep } from 'k6';
import { Counter } from 'k6/metrics';
import { localGuard, login, INGEST_URL, BASE_URL } from './lib/config.js';
import { checkIngest } from './lib/checks.js';
import { uuidV4 } from './lib/payloads.js';

const fraudVerified = new Counter('fraud_verified');
const fraudTimeout = new Counter('fraud_timeout');

export const options = { vus: 1, iterations: 1 };

export function setup() {
  localGuard();
  return { token: login() };
}

export default function (data) {
  const now = new Date();
  const run = __ENV.RUN_ID;

  const normal = submit(data, {
    id: uuidV4(),
    employee: `E-K6-N-${run}`,
    vendor: `V-K6-N-${run}`,
    amount: '1234.50',
    country: 'IN',
    category: 'office',
    invoice: null,
    offset: 0,
  }, now);
  pollDecision(data, normal, null);

  const r1Employee = `E-K6-R1-${run}`;
  const r1Vendor = `V-K6-R1-${run}`;
  submit(data, {
    id: uuidV4(),
    employee: r1Employee,
    vendor: r1Vendor,
    amount: '2500.00',
    country: 'IN',
    category: 'office',
    invoice: `INV-K6-${run}`,
    offset: 0,
  }, now);
  sleep(0.35);
  const r1Duplicate = submit(data, {
    id: uuidV4(),
    employee: r1Employee,
    vendor: r1Vendor,
    amount: '2500.00',
    country: 'IN',
    category: 'office',
    invoice: `inv-k6-${run}`,
    offset: 1,
  }, now);
  pollDecision(data, r1Duplicate, ['R1_duplicate_invoice']);

  let r3Last = null;
  for (let i = 0; i < 6; i++) {
    r3Last = submit(data, {
      id: uuidV4(),
      employee: `E-K6-R3-${run}`,
      vendor: `V-K6-R3-${run}-${i}`,
      amount: `${400 + i * 10}.00`,
      country: 'IN',
      category: 'meals',
      invoice: null,
      offset: i * 20,
    }, now);
    sleep(0.35);
  }
  pollDecision(data, r3Last, ['R3_velocity_burst']);

  submit(data, {
    id: uuidV4(),
    employee: `E-K6-R5-${run}`,
    vendor: `V-K6-R5-1-${run}`,
    amount: '3200.00',
    country: 'IN',
    category: 'travel',
    invoice: null,
    offset: 0,
  }, now);
  sleep(0.35);
  const r5Second = submit(data, {
    id: uuidV4(),
    employee: `E-K6-R5-${run}`,
    vendor: `V-K6-R5-2-${run}`,
    amount: '3800.00',
    country: 'SG',
    category: 'travel',
    invoice: null,
    offset: 2700,
  }, now);
  pollDecision(data, r5Second, ['R5_impossible_travel']);
}

function submit(data, scenario, now) {
  const payload = {
    txn_id: scenario.id,
    employee_id: scenario.employee,
    vendor_id: scenario.vendor,
    category: scenario.category,
    amount: scenario.amount,
    currency: 'INR',
    country: scenario.country,
    channel: 'card',
    invoice_no: scenario.invoice,
    occurred_at: new Date(now.getTime() + scenario.offset * 1000).toISOString(),
  };
  const response = http.post(`${INGEST_URL}/v1/transactions`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json', 'X-API-Key': __ENV.API_KEY },
  });
  checkIngest(response);
  return payload.txn_id;
}

function pollDecision(data, txnId, expectedCodes) {
  for (let i = 0; i < 40; i++) {
    const response = http.get(`${BASE_URL}/v1/transactions/${txnId}`, {
      headers: { Authorization: `Bearer ${data.token}` },
      timeout: '3s',
    });
    if (response.status === 200) {
      const row = response.json();
      if (row.model_version === 'rules-only' && row.decision) {
        if (expectedCodes === null) {
          fraudVerified.add(1);
          return;
        }
        const codes = (row.reasons || [])
          .filter((reason) => reason.type === 'rule')
          .map((reason) => reason.code);
        if (expectedCodes.every((code) => codes.includes(code))) {
          fraudVerified.add(1);
          return;
        }
      }
    }
    sleep(i < 10 ? 0.25 : i < 20 ? 0.5 : 1);
  }
  fraudTimeout.add(1);
}
