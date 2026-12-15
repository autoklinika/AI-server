/* WebUI Only — all Context Gauge models, native chat events; no provider telemetry. */
// Mirror Open WebUI's native function_call / function_call_output pairing.
function aiPlatformWorkStatusToolId(item) {
  const id = item?.call_id ?? item?.id;
  return typeof id === "string" && id.length ? id : null;
}
function aiPlatformWorkStatusToolCall(item) {
  return item?.type === "function_call" && !item.hidden && !!item.name && item.name !== "ask_user" &&
    ["completed", "in_progress"].includes(item.status) && !!aiPlatformWorkStatusToolId(item);
}
function aiPlatformWorkStatusToolPending(output, excludeId = null) {
  const items = Array.isArray(output) ? output : [];
  const received = new Set(items.filter(i => i?.type === "function_call_output").map(i => i.call_id));
  if (excludeId) received.add(excludeId);
  return items.some(i => aiPlatformWorkStatusToolCall(i) && !received.has(aiPlatformWorkStatusToolId(i)));
}
function aiPlatformWorkStatusReduce(previous, envelope, chatId, currentId, message) {
  if (!chatId || !currentId || envelope?.chat_id !== chatId || envelope.internal || envelope.shared) return previous;
  const same = previous?.chatId === chatId && previous?.messageId === currentId;
  const type = envelope.data?.type, data = envelope.data?.data ?? {};
  if (type === "chat:active" && data.active === false && (!envelope.message_id || envelope.message_id === currentId))
    return same ? null : previous;
  if (envelope.message_id !== currentId || message?.id !== currentId || message.role !== "assistant") return previous;
  if (message.done === true || message.error || message.bridgeCancelled ||
      type === "chat:tasks:cancel" || type === "chat:message:error" ||
      (type === "chat:completion" && (data.done === true || data.error)))
    return same ? {chatId, messageId: currentId, phase: null} : previous;
  if (!Object.hasOwn(aiPlatformContextGaugeModels, message.selectedModelId ?? message.model)) return same ? null : previous;
  let phase;
  if (type === "chat:active" && data.active === true) {
    // Native task started: waiting for the first visible token, NOT proven prompt prefill.
    // Avoid late start events and old tool/Continue output.
    if (!same && !data.pending_approval && !message.content &&
        !(Array.isArray(message.output) && message.output.length)) phase = "PENDING";
    if (same && data.pending_approval && previous.phase === "TOOL") phase = null;
  } else if (same && previous.phase === "TOOL" &&
             (type === "confirmation" || type === "input" || (type === "chat:completion" && data.pending_approval))) {
    phase = null;
  } else if (same && previous.phase === "TOOL" && type === "chat:completion" && Array.isArray(data.output)) {
    // Approval/result snapshots can clear TOOL; snapshots alone never start it.
    if (!aiPlatformWorkStatusToolPending(data.output)) phase = null;
  } else if (type === "response:completion") {
    const eventType = data.type;
    if (eventType === "response.reasoning_text.delta" && typeof data.delta === "string" && data.delta.length) phase = "THINK";
    else if (eventType === "response.output_text.delta" && typeof data.delta === "string" && data.delta.length) phase = "OUT";
    else if (["response.completed", "response.failed", "response.incomplete", "error", "response.function_call_arguments.delta"].includes(eventType)) phase = null;
    else if (eventType === "response.output_item.added" && data.item?.type === "function_call") phase = null;
    else if (eventType === "response.output_item.done" && data.item?.type === "function_call") {
      // The completed argument / dispatch item is native evidence of a submitted call.
      // It does not expose the instant execute_tool_call actually starts.
      const callId = aiPlatformWorkStatusToolId(data.item);
      const hasResult = Array.isArray(message.output) && message.output.some(
        i => i?.type === "function_call_output" && i.call_id === callId);
      if (aiPlatformWorkStatusToolCall(data.item) && !hasResult) phase = "TOOL";
      else if (same) {
        phase = previous.phase === "TOOL" && aiPlatformWorkStatusToolPending(message.output, callId) ? "TOOL" : null;
      }
    } else if (eventType === "response.output_item.done" && data.item?.type === "function_call_output" &&
               same && previous.phase === "TOOL") {
      phase = aiPlatformWorkStatusToolPending(message.output, data.item.call_id) ? "TOOL" : null;
    } else if (eventType === "response.output_item.done" && same &&
               ((data.item?.type === "reasoning" && previous.phase === "THINK") ||
                (data.item?.type === "message" && previous.phase === "OUT"))) phase = null;
  }
  if (phase === undefined) return previous;
  if (phase === null) return same && previous.phase === null ? previous : {chatId, messageId: currentId, phase: null};
  if (same && previous.phase === phase) return previous;
  return {chatId, messageId: currentId, phase};
}
function aiPlatformWorkStatusScope(previous, chatId, currentId) {
  return previous?.chatId === chatId && previous?.messageId === currentId ? previous : null;
}
function aiPlatformWorkStatusView(state, chatId, history, modelId) {
  const id = history?.currentId, message = history?.messages?.[id];
  if (!Object.hasOwn(aiPlatformContextGaugeModels, modelId) || !state || !chatId || !id || state.chatId !== chatId || state.messageId !== id ||
      message?.role !== "assistant" || message.done === true || message.error || message.bridgeCancelled ||
      (message.selectedModelId ?? message.model) !== modelId)
    return null;
  if (state.phase === "TOOL" && !aiPlatformWorkStatusToolPending(message.output)) return null;
  const icons = {
    PENDING: ["⇣", "Oczekiwanie na pierwszy token — kolejka, ładowanie lub przetwarzanie wejścia", "#3b82f6"],
    THINK: ["⟳", "THINK — Rozumowanie", "#c58a16"],
    OUT: ["⇡", "OUT — Generowanie odpowiedzi", "#16a34a"],
    TOOL: ["🔧︎", "TOOL — Wywołanie narzędzia, oczekiwanie na wynik", "#64748b"]
  };
  return Object.hasOwn(icons, state.phase) ? {phase: state.phase, glyph: icons[state.phase][0], label: icons[state.phase][1], color: icons[state.phase][2]} : null;
}
function aiPlatformWorkStatusRender(el, state, chatId, history, modelId) {
  const icon = el.querySelector("[data-ctx-phase]");
  if (!icon) return;
  const view = el.hidden ? null : aiPlatformWorkStatusView(state, chatId, history, modelId);
  icon.hidden = !view;
  icon.style.display = view ? "inline-block" : "none";
  icon.textContent = view?.glyph ?? "";
  icon.title = view?.label ?? "";
  icon.style.color = view?.color ?? "";
  if (view) {
    icon.setAttribute("aria-label", view.label);
    icon.removeAttribute("aria-hidden");
  } else {
    icon.removeAttribute("aria-label");
    icon.setAttribute("aria-hidden", "true");
  }
  const reduceMotion = typeof globalThis.matchMedia === "function" && globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches;
  icon.classList.toggle("animate-spin", view?.phase === "THINK" && !reduceMotion);
}
