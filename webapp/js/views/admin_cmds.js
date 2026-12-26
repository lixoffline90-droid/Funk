// Admin: saare bot commands ek jagah. Naya command bot mein jodo to yahan bhi ek line jodo.
// [command, kaam, aliases]
import { esc, icon, emptyHtml } from '../ui.js';

const GROUPS = [
  ['User: collect aur harem', [
    ['/start', 'Bot start karo'],
    ['/guess <naam>', 'Spawn hui waifu pakdo', '/protecc /collect /grab /hunt'],
    ['/claim', 'Daily free waifu'],
    ['/harem', 'Apna collection dekho (join zaroori)', '/collection'],
    ['/fav <id>', 'Favourite set karo'],
    ['/w <id>', 'Character ki info', '/info'],
    ['/find', 'Character dhundo'],
    ['/whmode', 'Harem sort / filter mode', '/harem_mode /hmode'],
    ['/whfav', 'Harem mein ek hi naam wale dikhao (off se reset)', '/haremfav'],
    ['/whstyle', 'Harem ka style', '/hstyle /style'],
    ['/wrarity', 'Apni rarity ginti', '/wrarities /rarities_me'],
    ['/wduplicate', 'Duplicate waifus', '/dupes /wdupes'],
    ['/rarities', 'Spawn rarity chances'],
    ['/profile [@username | id | mention]', 'Apni ya kisi ki profile (reply bhi)', '/me /myprofile'],
  ]],
  ['User: coins, market, trade', [
    ['/wpocket', 'Balance dekho', '/pocket /balance'],
    ['/wsend', 'Coins bhejo', '/sendcoins /pay'],
    ['/wtop', 'Coins leaderboard', '/cointop'],
    ['/market', 'Marketplace', '/marketplace'],
    ['/sellwaifu <id> <price>', 'Waifu bechne lagao'],
    ['/wbuy <listing_id>', 'Listing khareedo', '/buywaifu'],
    ['/cancelsell <listing_id>', 'Listing hatao', '/unsell'],
    ['/mylistings', 'Apni listings'],
    ['/trade <your_id> <their_id>', 'Waifu exchange'],
    ['/gift <id>', 'Reply karke apne harem se waifu gift karo (sabke liye)'],
    ['/redeem <CODE>', 'Code redeem karo'],
  ]],
  ['User: games, ranking, app', [
    ['/foot', 'Football game (sirf main chat)'],
    ['/footstatus', 'Football chances', '/fstatus'],
    ['/ball', 'Ball game (sirf main chat)'],
    ['/ballstatus', 'Ball chances', '/bstatus'],
    ['/top', 'Top collectors'],
    ['/ctop', 'Is group ke top'],
    ['/TopGroups', 'Top groups'],
    ['/giveaway', 'Chalu giveaway'],
    ['/myentry', 'Apni giveaway entry'],
    ['/giveaway_history', 'Purane giveaways'],
    ['/app', 'Web app kholo', '/shop'],
  ]],
  ['Group admin (sudo/owner bhi)', [
    ['/changetime', 'Kitne message par spawn ho', '/setchangetime'],
  ]],
  ['Uploader (approved, sudo, owner)', [
    ['/upload', 'Naya character add'],
    ['/update', 'Character edit'],
  ]],
  ['Sudo aur owner: characters', [
    ['/give <id>', 'Reply karke koi bhi waifu do, apne paas ho ya nahi'],
    ['/delete', 'Character delete'],
    ['/charkill', 'Character ko hatao (charkill)'],
    ['/resync', 'Character channel dobara sync'],
    ['/setrarity <number> <chance>', 'Rarity chance badlo', '/setrarityprob'],
    ['/spawn <id> <frequency> <Main/global>', 'Rarity spawn set; on|off aur list bhi'],
    ['/wallow <user_id>', 'Uploader banao (ya reply)'],
    ['/wdeny <user_id>', 'Uploader hatao (ya reply)'],
    ['/approvedlist', 'Uploaders ki list'],
  ]],
  ['Sudo aur owner: users aur economy', [
    ['/adminpanel', 'Ye admin panel kholo', '/adminhelp'],
    ['/banuser', 'User ban'],
    ['/unbanuser', 'User unban'],
    ['/bangroup', 'Group ban'],
    ['/unbangroup', 'Group unban'],
    ['/bannedlist', 'Banned list'],
    ['/wadd', 'Coins do', '/addcoins'],
    ['/wremove', 'Coins kaato', '/removecoins'],
    ['/TransferHarem <from> <to>', 'Poora harem transfer', '/tharem'],
    ['/marketstats', 'Market ke stats'],
    ['/broadcast', 'Sabko message'],
  ]],
  ['Sudo aur owner: codes aur giveaway', [
    ['/create_code <id> [uses]', 'Waifu redeem code', '/createcode'],
    ['/create_coincode <amount> [uses] [CODE]', 'Coin code', '/coincode'],
    ['/codes', 'Saare codes', '/codelist'],
    ['/delcode', 'Code delete'],
    ['/gcreate', 'Giveaway banao'],
    ['/cancel', 'Giveaway banana rok do'],
    ['/gdraw <giveaway_id>', 'Winner nikalo'],
    ['/gpaid <giveaway_id> <user_id>', 'Payment mark karo'],
    ['/gpaymentstatus <giveaway_id>', 'Payment status'],
  ]],
  ['Sirf SUDO_USERS list (owner ko bhi usme daalo)', [
    ['/ping', 'Bot speed'],
    ['/list', 'Users ki file'],
    ['/groups', 'Groups ki file'],
  ]],
  ['Sirf owner', [
    ['/stats', 'Total users aur groups'],
  ]],
  ['Sirf owner aur DEV_IDS (khatarnak)', [
    ['/eval', 'Code evaluate', '/e /ev /eva'],
    ['/exec', 'Code chalao', '/x /ex /exe /py'],
    ['/clearlocals', 'Eval variables saaf'],
  ]],
];

function listHtml(q) {
  const html = GROUPS.map(([title, rows]) => {
    const hit = rows.filter(r => (title + ' ' + r.join(' ')).toLowerCase().includes(q));
    return hit.length ? `<div class="sec"><h2 style="font-size:15px">${esc(title)}</h2></div>` + hit.map(([c, d, a]) =>
      `<div class="row"><span class="who" style="min-width:0;overflow-wrap:anywhere"><b>${esc(c)}</b><span class="sub">${esc(d)}${a ? '<br>' + esc(a) : ''}</span></span></div>`).join('') : '';
  }).join('');
  return html || emptyHtml('Koi command nahi mila.');
}

export function commandsView(box) {
  box.innerHTML = `<div class="search">${icon('search')}<input class="input" id="cmdq" type="search" maxlength="30" placeholder="Command ya kaam likho" aria-label="Search commands"></div><div id="cmds">${listHtml('')}</div>`;
  box.querySelector('#cmdq').oninput = e => { box.querySelector('#cmds').innerHTML = listHtml(e.target.value.trim().toLowerCase()); };
}
