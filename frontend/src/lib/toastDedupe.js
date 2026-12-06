// The same error can arrive from several requests at once (for example, every panel on a
// dashboard failing together). Giving identical messages one id makes them replace each other
// instead of stacking up on screen.
import toast from "react-hot-toast";

["error", "success"].forEach((kind) => {
  const original = toast[kind];
  toast[kind] = (message, options = {}) =>
    original(message, typeof message === "string" ? { id: `${kind}:${message}`, ...options } : options);
});
