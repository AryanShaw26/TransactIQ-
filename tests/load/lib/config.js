import http from 'k6/http';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8001';
const INGEST_URL = __ENV.INGEST_URL || 'http://localhost:8000';

export function localGuard() {
  const allowed = [
    'http://localhost:',
    'http://127.0.0.1:',
  ];
  if (!allowed.some((prefix) => BASE_URL.startsWith(prefix) || INGEST_URL.startsWith(prefix))) {
    throw new Error('Refusing non-local load-test target');
  }
  if (!__ENV.API_KEY) throw new Error('API_KEY is required');
  if (!__ENV.RUN_ID) throw new Error('RUN_ID is required');
  if (!__ENV.TEST_EMAIL || !__ENV.TEST_PASSWORD) throw new Error('TEST_EMAIL and TEST_PASSWORD are required');
}

export function login() {
  const response = http.post(
    `${BASE_URL}/v1/auth/login`,
    JSON.stringify({ email: __ENV.TEST_EMAIL, password: __ENV.TEST_PASSWORD }),
    { headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'TransactIQ' } },
  );
  if (response.status !== 200) throw new Error(`Login failed with status ${response.status}`);
  return response.json('access_token');
}

export { BASE_URL, INGEST_URL };
