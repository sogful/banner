export function status(state, now = Date.now()) {
    if (state.pcseen && now - state.pcseen < 90000) {
        if (state.manual === false) return "offline";
        if (state.pconline || state.manual === true) return "pc";
    }
    const connected = state.mobileconnected !== false && (!state.mobileseen || now - state.mobileseen < 180000);
    if (connected && state.mobilelast && now - state.mobilelast < 600000) return "mobile";
    return "offline";
}

export function deadline(state, now = Date.now()) {
    const times = [state.pcseen + 90000, state.mobilelast + 600000, state.mobileseen + 180000,
        state.retryat, state.nextfeed]
        .filter(value => value && value > now);
    return times.length ? Math.min(...times) : null;
}
