import type { AppProps } from "next/app";
import ThemeProvider from "../components/ThemeProvider";
import { LanguageProvider } from "../contexts/LanguageContext";
import "../styles/globals.css";

export default function App({ Component, pageProps }: AppProps) {
  return (
    <ThemeProvider>
      <LanguageProvider>
        <Component {...pageProps} />
      </LanguageProvider>
    </ThemeProvider>
  );
}
