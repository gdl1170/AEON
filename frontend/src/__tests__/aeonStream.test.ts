import { AeonSSEService } from '../../services/aeonStream';

describe('AeonSSEService', () => {
  const opened: string[] = [];
  beforeEach(() => {
    opened.length = 0;
    (global as any).EventSource = class {
      constructor(url: string) { opened.push(url); }
      close() {}
    };
    (global as any).fetch = jest.fn(() => Promise.resolve({ ok: false, json: async () => ({}) }));
  });

  it('opens one stream however many times the app mounts', () => {
    const service = new AeonSSEService();
    service.connect();
    service.connect();
    service.connect();
    expect(opened).toHaveLength(1);
  });
});
