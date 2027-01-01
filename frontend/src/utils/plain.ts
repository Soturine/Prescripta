/** Sem acento nem maiúscula, para comparar o que a pessoa digitou. */
export const plain = (text: string) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
