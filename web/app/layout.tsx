import type { Metadata } from "next";
import "./styles.css";
export const metadata: Metadata = {
  title: "AutoApply | Career workspace",
  applicationName: "AutoApply",
  appleWebApp: { title: "AutoApply" },
  icons: {
    icon: { url: "/autoapply-icon.png", sizes: "512x512", type: "image/png" },
    apple: "/autoapply-icon.png",
  },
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
