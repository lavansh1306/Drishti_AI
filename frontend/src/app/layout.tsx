import type { Metadata } from "next";
import "./globals.css";
import { VideoProvider } from "@/context/VideoContext";
import { Header } from "@/components/layout/Header";
import { ModalContainer } from "@/components/modals/ModalContainer";
import { Geist } from "next/font/google";
import { cn } from "@/lib/utils";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });

export const metadata: Metadata = {
  title: "DRISHTI AI",
  description:
    "DRISHTI AI (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI) - End-to-End Multimodal Video and Audio Analysis Pipeline",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={cn("h-full antialiased", "font-sans", geist.variable)}>
      <body className="min-h-screen bg-slate-100/80 text-slate-800 flex flex-col antialiased selection:bg-slate-800 selection:text-white">
        <VideoProvider>
          {/* Top Workflow Stepper Header */}
          <Header />

          {/* Main Content Workspace (Full Width Console) */}
          <div className="flex-1 flex flex-col min-w-0">
            <main
              id="main-content"
              tabIndex={-1}
              className="flex-1 p-4 sm:p-6 lg:p-8 space-y-6 max-w-[1600px] w-full mx-auto focus:outline-none"
            >
              {children}
            </main>
          </div>

          {/* Global Modal Overlays */}
          <ModalContainer />
        </VideoProvider>
      </body>
    </html>
  );
}
