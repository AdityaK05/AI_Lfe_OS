import type { NextConfig } from "next";

const apiOrigin = new URL(process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").origin;

// A publishable key encodes the Clerk frontend API host.
function clerkOrigins(): string[] {
  const key = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
  if (!key) return [];
  const host = Buffer.from(key.split("_")[2] ?? "", "base64").toString().replace(/\$$/, "");
  return /^[a-z0-9.-]+$/i.test(host) ? [`https://${host}`] : [];
}

const clerk = clerkOrigins();
const hasClerk = clerk.length > 0;
const devEval = process.env.NODE_ENV === "development" ? ["'unsafe-eval'"] : [];

const reportOnlyPolicy = [
  ["default-src", "'self'"],
  ["script-src", "'self'", "'unsafe-inline'", ...devEval, ...clerk, ...(hasClerk ? ["https://challenges.cloudflare.com"] : [])],
  ["style-src", "'self'", "'unsafe-inline'"],
  ["img-src", "'self'", "data:", "blob:", ...(hasClerk ? ["https://img.clerk.com"] : [])],
  ["font-src", "'self'"],
  ["connect-src", "'self'", apiOrigin, ...clerk, ...(hasClerk ? ["https://clerk-telemetry.com"] : [])],
  ["frame-src", "'self'", ...(hasClerk ? ["https://challenges.cloudflare.com"] : [])],
  ["worker-src", "'self'", "blob:"],
  ["object-src", "'none'"],
  ["base-uri", "'self'"],
  ["form-action", "'self'"],
]
  .map((directive) => directive.join(" "))
  .join("; ");

const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "Content-Security-Policy-Report-Only", value: reportOnlyPolicy },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  headers: async () => [{ source: "/:path*", headers: securityHeaders }],
};

export default nextConfig;
