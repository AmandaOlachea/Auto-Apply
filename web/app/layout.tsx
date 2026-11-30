import type { Metadata } from "next";
import "./styles.css";
export const metadata: Metadata = {
  title: "AutoApply | Career workspace",
  description: "Private job discovery and application review.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
