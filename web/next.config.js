/** Static export for Cloudflare Pages (architecture.md 13.4). Data comes from /data/*.json
 * (written by `mdrs export --format web`) or from the API when NEXT_PUBLIC_API_BASE is set. */
/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  reactStrictMode: true,
  trailingSlash: true,
  images: { unoptimized: true },
  basePath: process.env.NEXT_PUBLIC_BASE_PATH || '',
}

module.exports = nextConfig
