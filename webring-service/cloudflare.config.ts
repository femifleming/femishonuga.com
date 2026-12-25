import { defineConfig } from "@cloudflare/workers-types";

export default defineConfig({
  name: "webring-ring",
  main: "src/index.js",
  account_id: "7ff181abc3229d724c6c41bd98ddffb4",
  workers_dev: true,
  compatibility_date: "2024-01-01",
  routes: [
    { pattern: "ring.femishonuga.com/*", zone_id: "f0d0d04bbd94f2dac86b61d401b399dd" },
  ],
  vars: {
    WEBSITE_NAME: "aelrsty webring",
  },
});
