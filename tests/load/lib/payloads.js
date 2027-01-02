export function normalPayload(runId, vu, iteration) {
  return {
    txn_id: uuidV4(),
    employee_id: `E-K6-${runId}-${vu}`,
    vendor_id: `V-K6-${runId}-${vu}`,
    category: 'office',
    amount: '1234.50',
    currency: 'INR',
    country: 'IN',
    channel: 'card',
    occurred_at: new Date().toISOString(),
  };
}

export function uuidV4() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    const value = char === 'x' ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}
