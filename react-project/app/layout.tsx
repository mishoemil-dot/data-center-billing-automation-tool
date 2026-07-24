export const metadata = { title: 'Billing Efficiency Review' };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, fontFamily: "'Helvetica Neue',Helvetica,Arial,sans-serif" }}>
        {children}
      </body>
    </html>
  );
}
