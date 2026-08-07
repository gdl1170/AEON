import '@testing-library/jest-dom';

if (typeof Response === 'undefined') {
  class MockResponse {
    ok: boolean;
    status: number;
    headers: Record<string, string>;
    private body: string;

    constructor(body: string, init: { status?: number; headers?: Record<string, string> } = {}) {
      this.body = body;
      this.status = init.status || 200;
      this.ok = this.status >= 200 && this.status < 300;
      this.headers = init.headers || {};
    }

    async json() {
      return JSON.parse(this.body);
    }

    clone() {
      return new MockResponse(this.body, { status: this.status, headers: this.headers });
    }
  }

  (globalThis as Record<string, unknown>).Response = MockResponse;
}
