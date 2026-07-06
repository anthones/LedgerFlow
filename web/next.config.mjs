/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  eslint: {
    // Lint is run separately; don't block builds in this scaffold.
    ignoreDuringBuilds: true,
  },
};

export default nextConfig;
