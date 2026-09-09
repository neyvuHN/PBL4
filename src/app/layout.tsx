import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'PBL4 - AI Network Traffic Monitoring & Auto-Orchestration System',
  description: 'Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán bằng AI',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body className="antialiased min-h-screen bg-[#090d16] text-gray-100 p-4 md:p-6">
        <div className="max-w-7xl mx-auto">
          {children}
        </div>
      </body>
    </html>
  );
}
