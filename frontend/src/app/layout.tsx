import type { Metadata } from "next";
import { Fraunces, IBM_Plex_Sans, IBM_Plex_Serif, IBM_Plex_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/shared/sidebar";
import { CommandPalette } from "@/components/shared/command-palette";
import { Toaster } from "@/components/shared/toaster";

const display = Fraunces({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-display",
  weight: ["300", "400", "500", "600"],
  style: ["normal", "italic"],
});

const sans = IBM_Plex_Sans({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-sans",
  weight: ["300", "400", "500", "600"],
});

const serif = IBM_Plex_Serif({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-serif",
  weight: ["300", "400", "500", "600"],
  style: ["normal", "italic"],
});

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-mono",
  weight: ["300", "400", "500"],
});

export const metadata: Metadata = {
  title: "STARGRAPH · A celestial atlas of your code library",
  description: "Navigate, query and chart the relationships between your starred repositories.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Read stored theme synchronously before hydration so users don't see a flash
  // of the wrong color scheme. Inlined script runs before React mounts.
  //
  // SAFETY: this is a static string literal with no template interpolation and
  // no user input — it is not a dangerouslySetInnerHTML XSS surface. Do not
  // template anything from request data into noFlashScript.
  const noFlashScript = `try{
    var t = window.localStorage.getItem('stargraph-theme');
    if (t === 'light') { document.documentElement.classList.add('light'); }
  }catch(e){}`;

  return (
    <html
      lang="en"
      className={`${display.variable} ${sans.variable} ${serif.variable} ${mono.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: noFlashScript }} />
      </head>
      <body className="font-sans antialiased">
        <div className="flex min-h-screen">
          <Sidebar />
          <main className="relative flex-1 overflow-auto">
            <div className="mx-auto w-full max-w-6xl px-4 pt-16 pb-10 md:px-8 md:pt-10">
              {children}
            </div>
          </main>
        </div>
        <CommandPalette />
        <Toaster />
      </body>
    </html>
  );
}
