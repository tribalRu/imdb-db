import { endpointConfigs } from "../src/config/endpoints.ts";
import { buildRequest } from "../src/lib/request-builder.ts";
import {
  buildReimportRequest,
  readErrorDetail,
  REIMPORT_CONFIRM_TEXT,
  reimportMessage,
} from "../src/lib/reimport.ts";

function assertEqual(
  actual: unknown,
  expected: unknown,
  message: string,
): void {
  if (actual !== expected) {
    throw new Error(
      `${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`,
    );
  }
}

// --- the ingest form sends a real boolean ---

const ingest = endpointConfigs.find((entry) => entry.id === "ingest");
if (!ingest) {
  throw new Error("ingest endpoint config is missing");
}

const forceField = ingest.fields.find((field) => field.key === "force");
if (!forceField) {
  throw new Error("ingest endpoint declares no force field");
}
assertEqual(forceField.type, "boolean", "force field type");
assertEqual(forceField.in, "body", "force field location");

const checked = buildRequest(ingest, {
  data_set: "title.ratings.tsv",
  force: "true",
});
assertEqual(checked.body?.force, true, "checked force is the boolean true");
assertEqual(
  checked.body?.data_set?.length,
  1,
  "the dataset list is unaffected by the force field",
);

const unchecked = buildRequest(ingest, {
  data_set: "title.ratings.tsv",
  force: "false",
});
assertEqual(
  unchecked.body?.force,
  false,
  "unchecked force is the boolean false",
);

const unset = buildRequest(ingest, { data_set: "title.ratings.tsv" });
assertEqual(
  unset.body?.force,
  undefined,
  "an unset boolean field is left out of the body",
);

// --- the header button builds the forced request ---

assertEqual(
  REIMPORT_CONFIRM_TEXT,
  "Re-import all datasets? IMDb publishes full dumps, so this re-downloads every dataset (~30 GB) and takes hours.",
  "confirmation text",
);

const withToken = buildReimportRequest("secret");
assertEqual(withToken.url, "/api/ingest", "reimport url");
assertEqual(withToken.method, "POST", "reimport method");
assertEqual(withToken.body, '{"force":true}', "reimport body");
assertEqual(
  withToken.headers.Authorization,
  "Bearer secret",
  "the bearer token is sent",
);

const withoutToken = buildReimportRequest("");
assertEqual(
  withoutToken.headers.Authorization,
  undefined,
  "no bearer header without a token",
);

// --- the outcome messages ---

assertEqual(reimportMessage(200, null), "Reimport started", "success message");
assertEqual(
  reimportMessage(409, null),
  "An import is already running",
  "conflict message",
);
assertEqual(
  reimportMessage(401, "Invalid token"),
  "Failed to start import: Invalid token",
  "error message carries the api detail",
);
assertEqual(
  reimportMessage(500, null),
  "Failed to start import (500)",
  "error message falls back to the status code",
);

const detailFromJson = await readErrorDetail(
  new Response(JSON.stringify({ detail: "Invalid token" }), { status: 401 }),
);
assertEqual(detailFromJson, "Invalid token", "detail is read from the body");

const detailFromGarbage = await readErrorDetail(
  new Response("not json", { status: 500 }),
);
assertEqual(detailFromGarbage, null, "a non-json body has no detail");

const detailFromOtherShape = await readErrorDetail(
  new Response(JSON.stringify({ detail: 42 }), { status: 500 }),
);
assertEqual(detailFromOtherShape, null, "a non-string detail is ignored");

console.log("OK: force flag and reimport button behaviour are pinned");
