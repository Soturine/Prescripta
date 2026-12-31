export type DemoRequest = {
  id: number;
  method: string;
  path: string;
  headers: Record<string, string>;
  body: ArrayBuffer;
};

export type DemoReply =
  | { type: "progress"; step: "download"; percent: number }
  | { type: "progress"; step: "start" }
  | { type: "ready" }
  | { type: "failed"; message: string }
  | { type: "reply"; id: number; status: number; headers: [string, string][]; body: ArrayBuffer }
  | { type: "reply"; id: number; error: string };
