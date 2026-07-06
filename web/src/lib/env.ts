// Centralised, lightly-validated environment access for server code.

function required(name: string, fallback?: string): string {
  const value = process.env[name] ?? fallback;
  if (value === undefined || value === "") {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return value;
}

export const env = {
  DATABASE_URL: required(
    "DATABASE_URL",
    "postgresql://ledgerflow:ledgerflow@localhost:5432/ledgerflow",
  ),
  S3_ENDPOINT: required("S3_ENDPOINT", "http://localhost:9000"),
  S3_REGION: required("S3_REGION", "us-east-1"),
  S3_ACCESS_KEY: required("S3_ACCESS_KEY", "minioadmin"),
  S3_SECRET_KEY: required("S3_SECRET_KEY", "minioadmin"),
  S3_BUCKET: required("S3_BUCKET", "ledgerflow"),
  S3_FORCE_PATH_STYLE: (process.env.S3_FORCE_PATH_STYLE ?? "true") === "true",
};
