/** @type {import('next').NextConfig} */
const nextConfig = {
  // Build to static files in web/out. The AskSheet API server serves them at "/".
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
