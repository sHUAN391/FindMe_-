import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: '爆款结构迁移引擎',
  description: '样例拆解 · 结构迁移 · Gap识别 · 视频重组 AI 创作平台',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
