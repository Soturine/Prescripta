import { z } from "zod";

import i18n from "./index";

// Sem isto, uma regra sem texto próprio mostra a mensagem interna da biblioteca, em inglês.
z.config({
  customError: (issue) => {
    if (issue.code === "too_small") {
      const key = issue.origin === "string" ? "tooShort" : issue.inclusive === false ? "above" : "atLeast";
      return i18n.t(`validation.${key}`, { limit: String(issue.minimum) });
    }
    if (issue.code === "too_big") {
      return i18n.t(issue.origin === "string" ? "validation.tooLong" : "validation.atMost", { limit: String(issue.maximum) });
    }
    if (issue.code === "invalid_type") {
      if (issue.expected === "int") return i18n.t("validation.integer");
      if (issue.expected === "number") return i18n.t("validation.number");
      return i18n.t("validation.required");
    }
    return i18n.t("validation.invalid");
  },
});
