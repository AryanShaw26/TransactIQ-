import http from 'k6/http';
import { Trend, Rate } from 'k6/metrics';
import { localGuard, login, BASE_URL } from './lib/config.js';

const summaryDuration = new Trend('transactions_duration');
const alertDuration = new Trend('alerts_duration');
const dashboardDuration = new Trend('dashboard_duration');
const endpointFailure = new Rate('endpoint_failure');

export const options = {
  scenarios: {
    staged: {
      executor: 'ramping-vus',
      startVUs: 5,
      stages: [
        { duration: '1m', target: 5 },
        { duration: '2m', target: 10 },
        { duration: '2m', target: 20 },
        { duration: '30s', target: 0 },
      ],
    },
  },
  thresholds: {
    endpoint_failure: ['rate<0.01'],
  },
};

export function setup() {
  localGuard();
  return { token: login() };
}

export default function (data) {
  const headers = { Authorization: `Bearer ${data.token}` };
  const tx = http.get(`${BASE_URL}/v1/transactions?limit=50`, { headers, tags: { endpoint: 'transactions' } });
  summaryDuration.add(tx.timings.duration);
  endpointFailure.add(tx.status !== 200);

  const alerts = http.get(`${BASE_URL}/v1/alerts?status=OPEN&limit=50`, { headers, tags: { endpoint: 'alerts' } });
  alertDuration.add(alerts.timings.duration);
  endpointFailure.add(alerts.status !== 200);

  const dashboard = http.get(`${BASE_URL}/v1/analytics/summary?window=24h`, { headers, tags: { endpoint: 'dashboard' } });
  dashboardDuration.add(dashboard.timings.duration);
  endpointFailure.add(dashboard.status !== 200);
}
