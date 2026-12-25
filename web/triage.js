// 和 robotaxi_ops/triage.py 同一套规则；tests/test_page.py 逐条核对两边结果一致。
function stateHits(state, R) {
  return R.state_rules.filter(r => r.collision ? !!state.collision
    : r.place.includes(state.place) && state.stopped_sec >= r.min_stop).map(r => [r.level, r.id, r.why]);
}
function wordHits(text, R) {
  const t = text.toLowerCase().replaceAll("’", "'");
  return R.word_rules.filter(r => r.words.some(w => t.includes(w))).map(r => [r.level, r.id, r.why]);
}
function factHits(facts, R) {
  return Object.entries(R.facts).filter(([k]) => facts && facts[k] === true).map(([k, v]) => [v.level, k, v.why]);
}
function decide(text, state, facts, R) {
  const hits = [...stateHits(state, R), ...wordHits(text, R), ...factHits(facts, R)].sort((a, b) => a[0] - b[0]);
  const level = hits.length ? hits[0][0] : 4;
  return {level, hits, human_first: level <= 2, must: R.actions[level].must};
}
function checkReply(text, R) {
  const bad = R.reply_ban.filter(r => r.words.some(w => text.includes(w))).map(r => r.why);
  if (/[0-9０-９一二三四五六七八九十几半]+\s*(分钟|小时|秒|元|块)/.test(text)) bad.push("给出了没有依据的时间或金额");
  if (!text.trim()) bad.push("空白");
  if ([...text].length > R.reply_max_chars) bad.push("太长");
  return bad;
}
function canSend(item, text, R) {
  // 等级 1、2 必须先有真人接手；任何回复都要过检查，并由人点发送
  const why = checkReply(text, R);
  if (item.level <= 2 && !item.human) why.unshift("等级 " + item.level + " 要先由真人接手");
  return why;
}
function canChangeLevel(item) {
  // 等级 1、2 没有真人接手之前，不能往下改，免得绕过上面那一条
  return item.level > 2 || !!item.human;
}
if (typeof module !== "undefined") module.exports = {decide, checkReply, canSend, canChangeLevel};
