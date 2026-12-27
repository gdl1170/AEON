import { openLiveStream } from "../../lib/liveStream";
import { AeonSSEService } from "../../services/aeonStream";

class FakeSource {
  static all: FakeSource[] = [];
  readyState = 0;
  onopen?: () => void;
  onerror?: () => void;
  onmessage?: (e: MessageEvent) => void;
  constructor(public url: string) { FakeSource.all.push(this); }
  close() { this.readyState = 2; }
  fail(state: number) { this.readyState = state; this.onerror?.(); }
}

beforeEach(() => {
  jest.useFakeTimers();
  FakeSource.all = [];
  (global as unknown as { EventSource: unknown }).EventSource = FakeSource;
  global.fetch = jest.fn(() => Promise.reject(new Error("offline"))) as never;
});
afterEach(() => jest.useRealTimers());

it("reopens after the server refused the connection, and stops when closed", () => {
  const states: boolean[] = [];
  const close = openLiveStream("/s", () => undefined, (c) => states.push(c));
  FakeSource.all[0].fail(0); // dropped: the browser retries by itself
  jest.advanceTimersByTime(10000);
  expect(FakeSource.all).toHaveLength(1);
  FakeSource.all[0].fail(2); // HTTP error while the backend restarts
  jest.advanceTimersByTime(3000);
  expect(FakeSource.all).toHaveLength(2);
  FakeSource.all[1].onopen?.();
  expect(states).toEqual([false, false, true]);
  FakeSource.all[1].fail(2);
  close();
  jest.advanceTimersByTime(10000);
  expect(FakeSource.all).toHaveLength(2);
});

it("the top bar stream never gives up", () => {
  const service = new AeonSSEService();
  service.connect();
  for (let i = 0; i < 30; i++) {
    FakeSource.all[FakeSource.all.length - 1].fail(2);
    jest.advanceTimersByTime(15000);
  }
  expect(FakeSource.all).toHaveLength(31);
  service.destroy();
});

it("reopens a connection that stays open but silent (proxy, backend restarted)", () => {
  const close = openLiveStream("/s", () => undefined);
  FakeSource.all[0].onopen?.();
  jest.advanceTimersByTime(20000);
  FakeSource.all[0].onmessage?.({} as MessageEvent);
  jest.advanceTimersByTime(20000);
  expect(FakeSource.all).toHaveLength(1);
  jest.advanceTimersByTime(20000);
  expect(FakeSource.all).toHaveLength(2);
  expect(FakeSource.all[0].readyState).toBe(2);
  close();
  jest.advanceTimersByTime(60000);
  expect(FakeSource.all).toHaveLength(2);
});
