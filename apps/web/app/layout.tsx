export const metadata = {
  title: "Mining Intelligence Platform",
  description: "AI infrastructure for mining exploration and decision support",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
