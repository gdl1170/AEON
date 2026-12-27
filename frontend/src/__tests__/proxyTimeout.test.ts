// A large upload answers after more than the proxy's default 30 s.
it("the API proxy waits for a large upload", () => {
  const config = require("../../next.config.js");
  expect(config.experimental.proxyTimeout).toBeGreaterThanOrEqual(10 * 60 * 1000);
});
