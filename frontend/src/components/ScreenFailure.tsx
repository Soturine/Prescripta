import { Component, type ReactNode } from "react";
import { withTranslation, type WithTranslation } from "react-i18next";

// O texto do navegador para um arquivo de tela que não pôde ser lido. Cada um escreve de um jeito.
const MISSING_FILE = /dynamically imported module|importing a module script|preload css/i;

type Props = WithTranslation & { children: ReactNode };

/** Uma tela que falha não leva o menu junto, e diz o que fazer. */
class ScreenFailure extends Component<Props, { error: unknown }> {
  state = { error: null };

  static getDerivedStateFromError(error: unknown) {
    return { error };
  }

  render() {
    const { children, t } = this.props;
    const { error } = this.state;
    if (error === null) return children;
    const message = String((error as Error).message ?? "");
    const kind = !navigator.onLine ? "offline" : MISSING_FILE.test(message) ? "updated" : "broken";
    return (
      <div className="mx-auto grid max-w-lg gap-3 p-6 text-ink" role="alert">
        <h1 className="text-2xl font-bold">{t(`shell.failure.${kind}.title`)}</h1>
        <p className="text-slate-600">{t(`shell.failure.${kind}.body`)}</p>
        <button className="btn-primary justify-self-start" onClick={() => window.location.reload()} type="button">{t("shell.failure.reload")}</button>
      </div>
    );
  }
}

export default withTranslation()(ScreenFailure);
