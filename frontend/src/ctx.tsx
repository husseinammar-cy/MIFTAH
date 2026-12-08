import { ReactNode, createContext, useCallback, useContext, useEffect, useState } from "react";
import { Lang, translate } from "./i18n";

type Toast = { id: number; kind: "ok" | "err"; msg: string };
interface Ctx { lang: Lang; setLang: (l: Lang) => void; theme: "dark" | "light"; toggleTheme: () => void; t: (s: string) => string; toast: (msg: string, kind?: "ok" | "err") => void }
const C = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(C);

export function AppProvider({ children }: { children: ReactNode }) {
  const [lang, setLangS] = useState<Lang>((localStorage.getItem("miftah_lang") as Lang) || "en");
  const [theme, setTheme] = useState<"dark" | "light">((localStorage.getItem("miftah_theme") as "dark" | "light") || "dark");
  const [toasts, setToasts] = useState<Toast[]>([]);
  useEffect(() => { document.documentElement.dir = lang === "ar" ? "rtl" : "ltr"; document.documentElement.lang = lang; localStorage.setItem("miftah_lang", lang); }, [lang]);
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem("miftah_theme", theme); }, [theme]);
  const toast = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts(x => [...x, { id, kind, msg }]);
    setTimeout(() => setToasts(x => x.filter(y => y.id !== id)), 4200);
  }, []);
  const value: Ctx = { lang, setLang: setLangS, theme, toggleTheme: () => setTheme(x => (x === "dark" ? "light" : "dark")), t: s => translate(lang, s), toast };
  return <C.Provider value={value}>{children}<div className="toasts" aria-live="polite">{toasts.map(x => <div key={x.id} className={`toast ${x.kind}`}>{x.msg}</div>)}</div></C.Provider>;
}
