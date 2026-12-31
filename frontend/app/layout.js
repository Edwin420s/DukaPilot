import "./globals.css";
import { AppProvider } from "@/lib/authContext";

export const metadata = {
  title: "DukaPilot | Daily Money Control for Independent Shops",
  description:
    "Know what your shop earned today, where your money went, who owes you, and how much is safe to spend on your next stock order.",
  manifest: "/manifest.json",
};

export const viewport = {
  themeColor: "#1F513F",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-paper text-ink antialiased">
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}
