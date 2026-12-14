# Dungeon Crawler Carl TTRPG — Stats & Combat Rules Reference

A working summary of how character stats and combat work in the *Dungeon Crawler Carl Roleplaying Game* (Renegade Game Studios). Bare page numbers (p58) refer to the **Core Rulebook**'s printed pages. The Starter Set books are cited by name: **RfS** = *Rules for Survival*, **C&C** = *Crawlers & Customization*, **GMT** = *Game Master's Campaign Toolkit*, **Atlas** = *Atlas: Tutorial Floors*. This is a paraphrased reference, not a substitute for the books.

Used by the app in two places: the **DCC Session 0** chat assistant reads this file, and the character sheet math follows the formulas in sections 1–3.

**The golden rule (p55, p59):** The GM never rolls a d20. Players roll everything, including dodging attacks. Mobs have fixed numbers that become the Difficulty of the players' rolls.

---

## 1. Stats

### The five core stats (p56)
| Stat | Covers | Also drives |
|---|---|---|
| **Strength (STR)** | Physical power, melee | Melee to-hit and damage |
| **Intelligence (INT)** | Smarts, knowledge | **Mana** (1 Mana per point of the Enhanced INT *score*) and most Spells |
| **Constitution (CON)** | Toughness, stamina | **Health** (each Health Bar slot is worth the CON mod) |
| **Dexterity (DEX)** | Agility, coordination | **Evade**, ranged to-hit |
| **Charisma (CHA)** | Presence, influence | Social skills, attracting viewers |

There is no Wisdom stat.

**Score vs. mod (p57):** The full name ("Intelligence") means the *score*. The abbreviation ("INT") means the *modifier*. Mods are what get added to rolls.

**Unenhanced vs. Enhanced (p57):**
- **Unenhanced:** base score plus Race, Class, stat potions, permanent transformations, and level-up stat points.
- **Enhanced:** Unenhanced plus gear, Spells, and Buffs.
- **The stat mod is always based on the Enhanced score** (p110).

### Stat mod table (Table 2 p57 / Table 20 p110)
| Enhanced score | Mod |
|---|---|
| 1–2 | +1 |
| 3–5 | +2 |
| 6–9 | +3 |
| 10–19 | +4 |
| 20–49 | +5 |
| 50–99 | +6 |
| 100–149 | +7 |
| 150–199 | +8 |
| 200–299 | +9 |
| 300+ | +10 |

### Starting stats (p109)
A typical new Human crawler has scores between 2 and 6. Pick one method:
- **Standard array:** assign 2, 3, 4, 5, 6 to the five stats, each number used once.
- **Random:** in order STR, INT, CON, DEX, CHA, roll 1d6 per stat and reroll any 1s. No swapping afterwards.

Write the same value in Unenhanced and Enhanced at creation.

---

## 2. Derived values (character sheet math)

| Value | Formula | Page |
|---|---|---|
| **Health Bar** | 10 slots; each slot's value = CON mod. Total Health = CON mod × 10 | p111 |
| **Mana (max)** | = Enhanced Intelligence *score* (not the mod) | p111 |
| **Evade** | Not a static number. An Evade Check = d20 + DEX mod (+ any Evade Buffs from gear or skills). The sheet's Evade box records that bonus | p110–111 |
| **Damage Resistance (DR)** | From armor (worn or natural), magic, and Buffs | p93 |
| **Move** | 20 ft per Move Action | p112 |
| **Step** | 10 ft, free with every Action taken in combat | p112 |
| **AI Favor** | Humans start with 1. Animal crawlers start with 0 (they spent it) | p112 |
| **Size** | Humans are Medium (4) | p112 |
| **Popularity** | Starts at none; gained later (Third Floor crawlers gain some) | p112, p279 |
| **Skill check bonus** | d20 + Skill Rank + Stat mod | p58 |
| **Attack to-hit** | d20 + Attack Skill Rank + Stat mod (melee usually STR, ranged DEX, spells INT) | p82–83 |

**Starting Spell (p111):** every crawler knows **Heal** (Interrupt, Mana cost 2, self only, heals 2 Health Bar slots).

**Hotlist (p111–112):** 10 slots. Spells, potions, scrolls, and swap weapons must be on the Hotlist to use quickly. Up to 999 copies of the same item share one slot.

---

## 3. Session 0 character creation (p101–113)

1. **Background skills.** Each pick is one category, then 2 of its 3 skills:
   - Childhood (Table 12): Rank 1.
   - Adolescence (Table 13): Rank 1.
   - Career (Table 14): Rank 3.
   - Hobby (Table 15): Rank 2.
   - No double-dipping: the same skill can't come from two backgrounds.
   - Only write skills with Rank 1+.
2. **Combat skills.**
   - Humans always get **Unarmed Combat at Rank 3** (animals get Slice Attack at Rank 3).
   - The second combat skill comes from one of:
     - **a weapon** you brought, as its weapon skill at Rank 3;
     - **a low-cost Attack Spell** at Rank 3 (needs Intelligence 4+), plus 5 Standard Mana Potions;
     - **no weapon:** a Hand-to-Hand skill (Pugilism, Foot Soldier, Noggin Nocker, Wrasslin') at Rank 3 with its Damage Effect, plus a Bronze Weapon Box.
3. **Stats:** use the standard array or roll (section 1), then record the mods.
4. **Evade:** record the DEX mod as the Evade bonus.
5. **Health Bar:** write the CON mod in all 10 slots.
6. **Mana and Spells:**
   - Max Mana = Enhanced Intelligence score.
   - Add Heal to the Hotlist.
7. **Move 20 / Step 10.**
8. **AI Favor and size:** AI Favor 1 (Human); size Medium (4).
9. **Past Trauma, Loose End, and Regret:** one of each (Tables 22–24).
10. **Starting gear** (p113+).

Each skill's **Check Type** is one of:
- **Evade:** all Attack skills, rolled against the target's Evade.
- **Passive:** never rolled.
- **Unopposed** or **Opposed:** see each skill's entry.

**Extra creation details (C&C p4–19):**
- **Background tables:** Childhood (Table 1), Adolescence (Table 2), Career (Table 3) and Hobby (Table 4), 12 entries each, every entry listing 3 Skills with their Stat (C&C p8–9). Roll 1d12 or choose.
- **Animal crawler:** with GM approval, one crawler can be an Earth animal. It gives up its starting AI Favor, uses the animal background tables instead (Youth, Training, Adult, Quirk; C&C p10–11), starts with Slice Attack 3 instead of Unarmed Combat, and is Size 1–5 by species.
- **Crawler name and number:** "Crawler <first name>", plus extra letters of a surname if needed. The number is first come, first served (pick 500,000–12,900,000 to avoid novel characters).
- **Parties:** crawlers who enter together are auto-grouped. They share experience, see each other on the map, and can message each other by thought.
- **Hand-to-hand option:** comes with a "New Achievement!" and a Bronze Weapon Box holding a weapon with a built-in drawback (C&C p13).
- **Starting stuff (Step 10):**
  - the clothes they're wearing;
  - one weapon for their starting combat Skill (or none, if going hand-to-hand);
  - one interesting or useful item;
  - some "weird stuff."
  - A unique weapon is recorded as the closest listed weapon, e.g. "Tire Iron (Club)" or "Boffer sword (Longsword, d4 base die)".
- **Popularity:** none at creation. It starts on the Second Floor.
- **Weapon base damage:** every weapon is its die + Stat mod. Examples: Club 1d6+Str, Improvised Weapons 1d4+Str, Dagger 1d4, Axe 1d6+Str, Warhammer 1d10+Str (two-handed). Rank 5 adds another base die (C&C p23–26).

Third Floor (Level 10) crawlers, Races, and Classes are covered on p115+ (not summarized here).

---

## 4. Checks and Difficulty

**Core check (p58):** d20 + Stat mod + Skill Rank (+ Buffs / − Debuffs), compared against the Difficulty. Meeting it counts as success.

**Untrained (p58):**
- Attack or Utility skills: you can try, but roll with Disadvantage and add only the Stat mod.
- Spells: need Ranks, unless cast from a scroll.
- Passive skills: can't be attempted untrained.

**Difficulty formulas (p59), where F = current Floor number:**
| Check | Difficulty |
|---|---|
| Opposed (someone resists you) | 10 + their relevant Stat mod + F |
| Unopposed (the dungeon itself) | 10 + 2F |
| Stat Check (no skill added) | 10 + F |

**Help (non-combat, RfS p19):** aid another crawler's non-combat check *before* the roll: +1d2 if you have no Ranks in that Skill, +1d6 if you do. (In combat, use Intervene instead.)

**Rival crawlers and odd NPCs on the Tutorial Floors (GMT p12):** treat checks against them as Unopposed: Difficulty 12 on the First Floor, 14 on the Second. Add about 5 if they're acting in their specialty; subtract 5 if the crawler exploits a weakness.

**Party Skill Check (p59–60):** everyone rolls. If half or more succeed, the party succeeds. No helping.
- An Amazing Success or better flips one failed party member to a success.
- A Major Fail or worse flips one success to a failure.

**Advantage / Disadvantage (p60):**
- Roll 2d20 and keep the higher (Advantage) or the lower (Disadvantage).
- Advantage and Disadvantage cancel each other one-for-one, and multiple sources of the same don't stack.
- **Mobs:** Advantage = +5 to that Mob's Difficulty; Disadvantage = −5.
- **A Disadvantaged mob attack** gives the target a free Evade Check. If that fails, the target can still spend an Action to Evade normally.

**Degrees of success (p60–61, combat effects p79–80):**
| Result | Meaning | In combat |
|---|---|---|
| Natural 20 (Critical Hit) | Best possible result; always hits | Roll **double the base damage dice**, then add the Stat mod and Buffs. On Evade: Advantage on your next attack vs. that Mob |
| Beat by 10+ (Amazing Success) | Extra impact | Attack: **+F bonus damage**. Evade: Advantage on your next attack vs. that Mob |
| Beat by 0–9 (Success) | It works | Attack hits; roll damage |
| Miss by 1–2 (Near Miss) | GM announces it | Allies can **Intervene** (+1d6) to turn it into a success |
| Miss by 3–9 (Fail) | It doesn't work (GM may fail forward) | Miss / fail to Evade |
| Miss by 10+ (Major Fail) | Fail with a consequence | Evade: take **+F extra damage** and a **Minor Injury** after combat |
| Natural 1 (Critical Fail) | Worst possible outcome; always misses | Evade: take **double damage** and a **Major Injury** after combat |

Critical results replace (don't stack with) the "by 10 or more" results. A crawler who Major or Critical Fails can't retry that skill in the same scene (p61).

**AI Favor (p61, p112):** spend 1 to either:
- reroll a d20 once per Check, before the result is announced (never a Natural 1); or
- gain one extra **non-Attack** Action in combat, once per round.

---

## 5. Combat

### Time and actions (p63–64)
- **Round:** about 10 seconds, containing every Mob's and crawler's Actions.
- **Each crawler gets 2 Actions per round.**
  - Actions can be split up and taken in any order, interleaved with teammates.
  - You can wait for a teammate, but you can't hold Actions into the next round.
- **Every Action includes a free 10 ft Step.**
- Use tokens or coins so everyone (especially the GM) can see who has Actions left.
- **Low-quality Mobs:** 1 Move Action + 1 other Action (usually an Attack) per round. They can move twice instead (p270).
- **Elites and Bosses:** **1 Action per crawler** in the fight, even if crawlers are down or dead (p81, p270).

### Starting combat (p80)
1. **Establish location:** where everyone is, terrain, and obvious threats.
2. **Surprise:** normally **Mobs act first**.
   - If the crawlers surprise unaware Mobs, they get **one free Action** before the first round. This happens only once.
   - Surprise is an INT-Opposed Ambush or Stealth check: 10 + Mob INT + F (p271).
   - Crawlers can't surprise Mobs that are already aware of them.

### The combat round (p80–86) — there is no initiative
1. **Mob Action Declaration:** the GM announces what every Mob will do: movement, which attacks, and whom they target.
2. **Crawler Reaction Phase:** crawlers can spend Actions on **Interrupts**. These count against their 2 Actions.
   - **Evade:** roll a separate Evade Check against every attack aimed at you this round. Difficulty = that Mob's attack value (10 + its attack Stat mod + F). A successful Evade against an Area Attack halves the damage.
   - **Intervene:** add 1d6 to an ally's d20 roll after it's announced (not Stat Checks). Best used on a Near Miss.
   - **Catcher** (needs Ranks in the Catcher skill): take the hit for an adjacent ally, stepping into place if needed. You can't Evade the hit you catch.
   - **Taunt:** INT-Opposed Taunt check that redirects a Mob's attack to you. You can then spend an Action to Evade.
   - **Healing:** cast a healing Spell or use a healing item. It applies *before* the Mob's damage.
3. **Mob Action Resolution:** the GM rolls damage for every attack that wasn't evaded (dice + Stat mod) and applies effects and Debuffs. Crawlers apply DR, then mark off Health Bar slots.
4. **Crawler Action Phase:** crawlers spend their remaining Actions in any order. The options:
   - **Attack:**
     - Roll d20 + Rank + Stat mod against the Mob's **Evade = 10 + DEX mod + F**.
     - Swapping in a Hotlist weapon is free as part of the attack.
     - Melee range is 5 ft (Reach weapons 10 ft). Ranged attacks beyond their range auto-fail.
     - Ranged and spell attacks made within an enemy's melee reach have Disadvantage.
   - **Cast a Spell:** pay its Mana. The Spell must be on the Hotlist.
   - **Make a Check:** use a skill.
   - **Look for Clues:** Boss fights only. An Unopposed Perception or Investigation check that reveals a clue.
   - **Healing:** First Aid, items, or Spells.
   - **Call a Play:** propose an Action and roll 2d6, keeping the higher. The ally who does it adds that to the check, or to damage if they already succeeded.
   - **Intervene:** as in Step 2.
   - **Move:** 20 ft plus a Step.
   - **Retrieve:** inventory → Hotlist or hand. The item can't be used in the same Action.
   - **Use a Hotlist item.**
5. **Clean Up:**
   - End-of-round effects apply: Buffs, Debuff damage, Regeneration.
   - Each **Dying** crawler's countdown drops by 1.
   - Everyone's Actions reset.
   - If one side is defeated, combat ends; otherwise go back to Step 1.

### Attack modifiers (p84–85)
- **Cover** (beyond melee range only), **darkness, severe weather, shifting ground:** attacker has Disadvantage.
- **High ground:** Advantage.
- **Size:**
  - Advantage against targets 4+ size classes bigger; Disadvantage against targets 4+ smaller.
  - A big attacker with a Disadvantaged melee attack adds its size value to damage.
  - Sizes: 1 Tiny, 2 Small, 3 Petite, 4 Medium, 5 Large, 6 Huge, 7 Colossal, 8 Gargantuan.
- **Unseen attackers:** Advantage. Attacking a target you can't see: Disadvantage.

### Area attacks (p83–84)
- One attack roll against a chosen target; on a hit, damage is rolled once and applied to everyone in the area, friend or foe.
- **Splash** zones take half damage.
- Evading halves the damage (a quarter in a splash zone). A Step can't get you out of the blast.
- Area types:
  - **Blast:** from the target point.
  - **Burst:** from the caster.
  - **Line:** 5 ft wide.
  - **Cone:** a 60° arc.

### Damage (p85, p93–94)
- **Damage roll:** base damage die from the skill (higher Ranks add dice) + Stat mod.
- **Unarmed attacks** add one Damage Effect (e.g., Iron Punch, Smush).
- **Order of reduction:**
  1. Damage Resistance (DR)
  2. Elemental Resistance (halves that type)
  3. Vulnerability (doubles that type)
  4. Immunity (zero, and ignores that damage's Debuffs)
- **Multiple damage types:** split the damage evenly and apply each type's rules to its share.

### Applying damage to the Health Bar (p94)
- If the remaining damage is **less than one slot's value, nothing happens.**
- Otherwise remove slots one at a time while the remaining damage still covers a slot's value. The leftover is ignored. In practice, **slots lost = damage ÷ slot value, rounded down.**
  - *Example:* 22 damage against 4-point slots removes 5 slots (20); the leftover 2 is lost.
- **Healing is always in whole slots** (e.g., Heal = 2 slots, i.e., 20%), never above 100%.

### 0% Health and Dying (p94, p97)
- **Crawlers at 0%** gain the **Dying** Debuff:
  - no Actions, no movement, no speech, no HUD;
  - they die after a number of rounds equal to their **CON mod**;
  - the countdown drops by 1 at each Clean Up **and** each time they would take damage;
  - healing at least 1 slot ends it. If they're healed during the Crawler Action Phase, they can still use any Actions they had left.
- **Mobs die instantly at 0%.** GM-controlled crawlers die slowly, like player crawlers.

### Debuffs (p95–97)
- No limit on how many a creature can have, but the same Debuff doesn't stack unless it says **Stackable**.
- **Debuff damage** happens at the end of each round and **bypasses DR** (other Resistances still apply).
- **Last-chance CON check:** if Debuff damage would drop a crawler to 0%, they first make a CON Stat Check (10 + F). On a success the Debuff ends and the damage is avoided.
- **On Mobs:** Debuff damage applies at end of round. Disadvantage = −5 to the Mob's relevant Difficulty, plus a free Evade against its attack. A "−X" penalty lowers the Mob's Difficulty by X.
- **Common Debuffs (Table 11, p97):**
  - **Burned:** 1d10+F fire per round. DEX check as an Action to put it out.
  - **Poisoned:** 1d8+F per round, Stackable, until an antidote.
  - **Blood Trail:** 1d6+F per round, Stackable, until bandaged or First Aid.
  - **Staggered:** next Action can't be a Move; an Attack has Disadvantage.
  - **Stunned:** Disadvantage on your next Check.
  - **Shocked:** lose your next Action.
  - **Paralyzed:** no Actions until the end of next round.
  - **Held:** no Move or Step; attacks against you have Advantage.
  - **Take Down:** prone; attacks against you have Advantage.
  - **Terrified:** no Move or Step, attacks have Disadvantage.
  - **Woozy:** no DEX mod on Attack or Evade.
  - **Blinded:** Disadvantage on sight-based checks.
  - **Muted:** no speaking or Spells.
  - **The Taint:** can't be healed.
  - **Fatigued:** −1 to all checks and half Move; Stackable until a long rest.
  - **More Debuffs from RfS Table 8 (p45–46):**
    - **Drowning:** 1d6+F per round until your head is above water.
    - **Enraged:** only Attack and Move Actions, for 2 rounds.
    - **Queasy:** your next rolled Action has Disadvantage.
    - **Sepsis:** Staggered, plus 1d10+F Poison per round until healed.
    - **Shit-Faced:** Disadvantage on all checks for 10 minutes.
    - **Sore as Shit:** −1 to all rolls for 1 hour.
    - **Stiff Legs:** no 10 ft Steps until the end of combat or 5 minutes.
  - **Durations worth remembering:**
    - Burned, Muted and The Taint last until the end of combat or 5 minutes.
    - Terrified ends at the end of the next round, or as soon as you lose an HB slot.
    - Held: escape with a Str-Opposed Dex Stat Check or Escape Artist.
    - Take Down: use your 10 ft Step to stand.
  - **Mob-specific Debuffs:** stat blocks often define their own, usually "1d6+F of a type at the end of each round until combat ends" (e.g. Rabies, Acid Goo; GMT p140–141).
- **Buffs (RfS p43–44):**
  - **Internal Buffs** are always on (e.g. Stat or Skill bonuses, Invisible, Iron Skin Potion = double DR for 30 minutes, Recovery = full Health once per 5 hours).
  - **External Buffs** trigger on an event, and the player chooses whether to fire them (e.g. a Resistance, Damage Reflection, Safe Fall).
  - **Rule of Three:** at most 3 External Buffs active. Choose them at the start of the crawling day; you may swap during a short rest.
- **Injuries (p96):**
  - **Minor Injury:** −2 to all checks until a short rest.
  - **Major Injury:** −5 until a long rest.
  - Taking the same injury twice makes it Long-Term (Minor: long rest; Major: full 30-hour day).

### Resting and recovery (p94–95)
| Rest | Health | Mana |
|---|---|---|
| Each full hour out of combat | +1 slot | +5 |
| Short rest (2 h) | +5 slots | Half of max Mana |
| Long rest (8 h) | Full (also clears Fatigued) | Full |
| Full day (30 h) | Full (needed for long-term injuries) | Full |

### Crawler vs. crawler (p87)
- PvP is off by default and needs table agreement.
- **This is the only time initiative is used:** each round both roll **d20 + DEX**; high goes first, ties are simultaneous. A sneak attack rolls first-round initiative with Advantage.
- Each player gets 1 Action, because their other Action is Evade.
- The attacker's attack total becomes the Difficulty of the defender's Evade.

---

## 6. Mobs and Bosses (p270–272)

| Entry | Mob | Boss |
|---|---|---|
| **Stats** | Base 1 in each stat, plus 3 points per Level | Base 5 in each stat, plus Table 50 points per Level |
| **Health Bar slots** | = Level (max 10); each slot = the Mob's CON mod | Table 50: Neighborhood 10+F, Borough 15+F, City 20+F, Province 25+F, Country 30+F, Floor 40+F |
| **Evade** (Difficulty to hit it) | 10 + DEX mod + F | Same |
| **Attack value** (Difficulty to Evade it) | 10 + attack Stat mod + F | Same |
| **Surprise** | 10 + INT mod + F | Same |
| **DR** | = Floor number (+1–2 if armored, −1–2 for casters). A Mob from another floor uses its home floor | Same |
| **Move** | 20 ft + Step typical for humanoids | — |
| **Actions per round** | 1 Move + 1 other | 1 per crawler in the fight |

**Mob level, floor, and damage dice (Table 51):**
| Mob levels | Damage dice | Typical floors |
|---|---|---|
| 1–4 | 1d | Tutorial floors |
| 5–9 | 2d | Tutorial floors |
| 10–29 | 3d | 3–4 |
| 30–59 | 5d | 5–7 |
| 60–99 | 7d | 8–10 |
| 100–159 | 9d | 11–13 |
| 160–249 | 12d | 14–16 |
| 250+ | 15d | 17–18 |

- d6 is the standard damage die.
- **Bosses** use the next row down from the floor's Mobs:
  - Neighborhood Bosses: low end of that range.
  - Borough Bosses: middle.
  - City Bosses: high end.
- Low-level Mobs appear in large numbers. Mobs at or above the party's level usually come in a group the size of the party.

**Mob vs. Mob (p83):** GMs don't roll d20s. Either pick the winner, compare stats, or roll 1d12 on Table 8:
| 1d12 | Result |
|---|---|
| 1 | Attacker Major Fails |
| 2–4 | Misses |
| 5–8 | Hits if its stat is higher |
| 9–11 | Hits |
| 12 | Amazing Success: +2F damage |

---

## 7. Time and the Tutorial Floors

**Game time (RfS p17):**
- **Action:** 2 per crawler per round.
- **Round:** 10 seconds.
- **Scene:** an encounter, or a stretch of time in one place.
- **A dungeon day is 30 hours.**

**Floor clock (RfS p17; Atlas p10, p15):**
- The collapse time is announced when a floor starts, and every crawler's HUD shows it.
- Book defaults: **First Floor 5 days, Second Floor 6 days** (both 30-hour days). The GM may change them.
- Crawlers still on the floor when it collapses die.

**Cooldowns (RfS p17):**
- **Once per round:** you can't spend both Actions on it.
- **Once per scene:** once per fight or bar visit.
- **Once per X hours:** 1 and 5 hours are common.
- **Once per day:** once per 30-hour day.
- **Once per floor:** resets when you reach a new floor.

**First Floor features (GMT p15; Atlas p10–15):**
- Crawlers get no gold here: First Floor Mobs drop none.
- Only Borant staff and the press can watch the First Floor, so there is **no audience or Popularity yet**.
- Crawlers may enter a stairwell whenever they like.
- Bosses can't leave their chambers.
- The Janitor Mob is Rats.
- Hallways are lit by green lichen (dim light). There is no night on the Tutorial Floors.
- **Tutorial Guilds** unlock the full Crawler Menu, Health Bar, minimap, achievements and loot boxes. Their guildmaster becomes the party's **Game Guide** through the Third Floor. Following a Game Guide's (or later a PR agent's) advice usually grants **1 AI Favor if the crawler has none** (GMT p7, p9).
- **Saferooms:** run by Bopcas. They sell food, rent rooms for resting, and show the recap.
  - Violence is punished on a three-strike scale:
    - 1st strike: frozen for 100 seconds.
    - 2nd strike: frozen for 1 hour.
    - 3rd strike: stripped of all gear and Inventory and dropped into a Mob nest.
  - Bathrooms count as saferooms.
- No official quests until the Third Floor. Tutorial "quest-like" rewards include: find a Tutorial Guild, kill a Mob, cast a Spell, first weapon damage, find or kill a Boss, form a party (Atlas p15).
- Traps can't be placed in rooms that contain a stairwell (GMT p14).

**Second Floor (Atlas p15–18; GMT p70+):**
- Hallways are lit by orange lichen.
- Mobs drop about 1d6 gold each.
- Bosses can leave their rooms.
- Crawlers can be invited onto interview shows.
- Popularity starts (section 12).

---

## 8. Exploring the dungeon (RfS p23–28)

**Light:**
- **Bright light:** no penalty.
- **Dim light** (lichen, or the edge of a torch's light): Disadvantage on Investigation, Perception and other sight-based checks.
- **Darkness:** Disadvantage on checks where seeing matters, and the ground counts as Difficult Terrain.
- **A torch** gives 20 ft of bright light and another 20 ft of dim light, for about an hour.

**Movement:**
- A Move Action is 20 ft, and each Action adds a 10 ft Step, so two Move Actions cover 60 ft. Move can be split across Actions.
- You can pass through allies' spaces, but not enemies'.
- **Difficult Terrain** (rubble, mud, shallow water, undergrowth) costs +1 ft per foot.
- **Climbing, crawling (moving while prone) and swimming** cost +1 ft per foot (+2 in Difficult Terrain), and may need an Unopposed Climbing or Swimming check.
- **Jumping** clears up to Rank + Str mod feet with an Unopposed Jumping check.
- **Dropping prone** is free and gives the Take Down Debuff. Standing up costs 10 ft of Move.
- **Picking an item up** costs 10 ft of Move.
- **Forced movement:**
  - **Pull:** toward the source.
  - **Push:** away from the source.
  - **Slide:** any direction.
- **Innate movement types:** Climb, Fly and Swim cost no extra Move. A flier that's knocked out or knocked prone falls.

**Travel pace:**

| Pace | Per minute | Per hour | Per day | Effect |
|---|---|---|---|---|
| Fast | 400 ft | 4 mi | 38 mi | Disadvantage on Perception and Survival; no hiding |
| Normal | 300 ft | 3 mi | 29 mi | None |
| Slow | 200 ft | 2 mi | 20 mi | Advantage on Perception and Survival to spot danger |

- A travel day assumes 10 hours of moving.
- Every 2 extra hours needs an Unopposed Endurance check, or the crawler gains Fatigued.
- Vehicle Move examples: skateboard 30, bicycle 40, sedan 80, sportscar 100, motorcycle 120.

**Racing:**
- Usually 3 legs. Each leg is a skill check + Move mod (Move ÷ 10, rounded down).
- NPC racers don't roll. They score 10 + Stat mod + F + Move mod.
- Place 1st, 2nd, 3rd… each leg. The lowest total of placements wins.

**Chasing:**
- Each leg, every chaser makes an Opposed check + Move mod against the quarry's Stat.
- Ground gained or lost per leg:
  - Amazing Success: +2 Ground.
  - Success: +1.
  - Near Miss: 0.
  - Fail: −1.
  - Major Fail: −2.
  - Critical Fail: out of the chase.
- +4 Ground catches the quarry right away; −4 loses it. After the last leg, a total of +1 or more catches it.

**Hiding:**
- Make an Opposed Hide in Shadows check against nearby foes' Intelligence. You need cover, dim light or darkness.
- Success gives the **Invisible** Buff until you're seen, fail a Hide check, or attack.

**Harsh conditions:**
- **Holding your breath:** you can for Con mod rounds. Failing a Swimming check in danger can give Drowning (1d6+F per round).
- **Falling:** 1d6 Bludgeoning per 10 ft (max 20d6), and you land prone.
- **Hunger:** for each 30-hour day without food, make a Survival check. On a fail, lose 3 HB slots and gain a stack of Fatigued.
- **Thirst:** for each day without water, lose 3 HB slots and gain a stack of Fatigued (no check).

---

## 9. Traps (GMT p14–15)

- On the Tutorial Floors, finding a trap is usually an Unopposed **Detect Trap** check. A notable crafted trap is Opposed by its maker's Int instead.
- **Totally hidden** (built by the dungeon): needs an Amazing Success to spot.
- **Something's off** (visible clues): a Standard Success spots it.
- **Obvious:** bonuses apply, many Skills work, or wary crawlers just notice it.
- **Damage:** dungeon and environmental traps usually deal **F d6**; crafted explosives also deal F d6, often to the whole party.
- **Other effects:** many traps apply Debuffs, immobilize, raise alarms, spawn Mobs, or drain hours from the collapse clock instead. Holding traps are scariest with 30 hours or less left.
- **Teleport traps** (a trigger plate plus an anchor) are rare on the Tutorial Floors.
- **Sample trap from the Core Rulebook:** the **Puke Can**, a crushed soda can that makes you vomit: −2 to all rolls until remedied.

---

## 10. Inventory, items and crafting (RfS p47–51; C&C p15)

**Inventory:**
- Weightless, with no encumbrance. Items can be pulled out instantly outside combat.
- Handing an item to another crawler means physically giving it to them.
- **Limits:**
  - **Living creatures die** in the Inventory (use pet carriers).
  - To store an item you must hold it unaided for 4 seconds. **Lift limit = Strength score × 15 lb.**
  - **Liquids** need a container.
  - **A lit or fusing explosive** can't be stored within 3 seconds of going off.
  - **Zero zones and show sets:** crawlers can't use their Inventory there.

**Hotlist:**
- 10 slots, with up to 999 of one item per slot.
- Swapping weapons from the Hotlist is free as part of an attack. Inventory → Hotlist costs a Retrieve Action.
- Items sitting in the Hotlist give no bonuses.

**Gear Slots:**
- One item each for Head, Torso, Arms, Legs and Feet.
- **Hands/Holding:** one item per hand plus one pair of gloves. A shield takes a hand; Two-Handed weapons take both.
- **Accessories:** up to 10, but only one belt and one cape.
- Only equipped gear gives bonuses.

**Wealth:** gold, tracked in one Inventory slot.

**Misc. Junk:**
- A point stands for a drawer full of household odds and ends.
- Spend 1 point to produce a common item (tape, gloves, an egg-beater; not food or water).

**Potions:**
- Usable straight from the Hotlist without drinking.
- In combat a potion costs an Action, but **healing potions can be used as an Interrupt**.
- **Max 1 potion every other round.** More than that causes Potion Sickness (Poisoned for 15 seconds).

**Scrolls and spellbooks:**
- **Scrolls:** cast a Spell once at a fixed Rank with no Mana cost, then crumble to dust.
- **Spellbooks:** teach one Spell. If the Rank isn't given, roll 1d6−1 (minimum 1) on the Tutorial Floors.

**Crafting on the Tutorial Floors** (no crafting tables or personal spaces yet):
- Only mundane items with few moving parts can be made.
- **Misc. Junk cost by item size:**

| Size | Tiny | Small | Petite | Medium | Large | Huge | Colossal | Gargantuan |
|---|---|---|---|---|---|---|---|---|
| Misc. Junk | 1 | 4 | 16 | 32 | 64 | 128 | 256 | 512 |

- **Time:** size × size hours (a size-2 mask takes 4 hours).
- **Check:** an Unopposed Fabricate check (Engineering if it has moving parts).
- **Salvage on a fail:**
  - Missed by 1–2: get all the Junk back.
  - Missed by 3–9: get half back.
  - Missed by 10+: get nothing back.

**Recaps:** every 30 hours, saferooms show the recap show, *Dungeon Crawler World*, which gives tips on Mobs, Neighborhoods and other crawlers.

---

## 11. Advancement: levels, Skills and grinding (C&C p42–44)

**Levels:**
- There are **no experience points**.
- **Every 2 hours of play, each party member gains 1 level.**
- **Finishing a Quest:** at least +1 level.
- **Killing a Boss:** every party member gains levels by Boss tier:

| Boss tier | Neighborhood | Borough | City | Province | Country | Floor |
|---|---|---|---|---|---|---|
| Levels gained | 1 | 2 | 3 | 4 | 5 | 6 |

- **Killing a crawler:** 1d6 levels.
  - If the victim was higher level, add the difference (max 15).
  - Otherwise subtract the difference (min 1).
- **Stats can't go up from levels until the Third Floor.** Until then, gear is the main way to raise Stats (Atlas p23).

**Skill advancement:**
- Mark a Skill whenever you roll it, whether you succeed or fail.
- An **advancement check** is 1d20 ≥ current Rank to gain +1 Rank. Then clear the marks.
  - Ranks 1–4: check every 2 hours of play.
  - Rank 5+: check at the end of each floor.
- **Ranks are capped at 15 on Floors 1–5.**
- Passive Skills mostly advance only through magic or Race/Class.
- A hand-to-hand Attack Skill and its Damage Effect advance separately: mark one or the other per use.
- Untrained Skills tried on the Tutorial Floors can be picked up at Rank 1.

**Grinding:**
- Grinding is a montage of killing low-level Mobs. There's no risk and no looting.
- Up to **5 hours a day** is safe. Each hour beyond needs an Unopposed Endurance check, or the hour is wasted and you gain Fatigued.
- **Before the grind,** the GM rolls once on **Tutorial Floor Grinding Complications** (GMT Table 2, d20):
  - 1–6: the Neighborhood's own complications.
  - 7: a tax patrol demands F × 100 gold.
  - 8: a rival party is grinding the same spot.
  - 9: the Mobs' mothers show up, at double level.
  - 10–16: nothing happens.
  - 17: the party gets lost and loses 10–40% of the remaining clock.
  - 18–19: a trap.
  - 20: a Mob drops something interesting.
- **Spending grind hours on a Skill:** once a Skill has collected hours equal to its Rank, make its advancement check. A Skill can be ground only once per day.
- **Bonus hours:** a Neighborhood Map adds 1 hour to a grind of 5+ hours; a Borough Field Guide adds 2.
- **Levels from grinding:** you gain a level after grinding hours equal to your current level. The lowest-level party member gains 1d2 levels instead.

---

## 12. Loot, achievements and Popularity

**Achievements** come with rewards: often a loot box, sometimes just a quip. Types:
- **Entry achievements:** for entering the dungeon in unusual circumstances.
- **Tutorial achievements:** frequent and generous on Floors 1–2 (Atlas p19–20).

**Loot boxes** are digital rewards delivered straight to the Inventory. They are never lying around the dungeon (Atlas p20–29).
- **Tiers, lowest to highest:** Bronze, Silver, Gold, Platinum, Legendary, Celestial.
- **Themes** include Adventurer, Assassin's, Asshole, Boss, Goblin, Looter, Lucky Bastard/Bitch, Mechanic's, Pet, Quest, Savage and Survivor's.
- **Boss Box tier matches the Boss tier:**
  - Neighborhood: Bronze.
  - Borough: Silver.
  - City: Gold.
  - Province: Platinum.
  - Country: Legendary.
  - Floor: Celestial.
- **Typical contents by tier:**
  - **Bronze:**
    - Healing Potion (5 HB slots)
    - Mana Potion (full)
    - armor with +1 DR
    - weak Spell scroll or tome
    - 1d6 bandages (each removes Blood Trail as an Action)
    - rope
    - 10 torches
    - basic dynamite (1d6, 0 ft Blast + 5 ft Splash)
    - usually 1d10 gold
  - **Silver:**
    - +2 Stat ring
    - +1 Skill Rank potion
    - spellbooks
    - 2 antidotes
    - 100 crawler biscuits
    - Good Healing Potion (6 slots)
    - good dynamite (2d6, 5 ft Blast + 5 ft Splash)
    - 1d10 × 100 gold
  - **Gold:**
    - +3 Stat ring
    - +2 Skill Rank potion
    - crafting tables
    - Healing Potion that restores 7 slots and mends a Minor Injury
    - Scroll of Upgrade
    - 1d6 × 1000 gold
  - **Platinum and above:**
    - +4 Stat or +10% Stat items
    - +3/+5 Skill Rank potions
    - stronger Healing Potions that mend Injuries
    - Celestial boxes: no gold, but divine or overpowered gear
- **Opening:** the Atlas suggests opening boxes in a saferoom.
- **Rolling up an enchanted item** (Atlas Tables 2–6): roll 1d6 for the type (mundane item or weapon, clothing, or accessory), then 1d6 on that type's table. The tables give:
  - a Stat or Skill bonus;
  - a Buff;
  - a Passive Skill at Rank = F;
  - a Resistance;
  - +1 DR;
  - a once-per-floor full heal or full Mana;
  - an inherent Spell (no Mana; cooldown about 2 hours per Rank);
  - "something unique."

**Looting:**
- Bosses always drop a map:
  - **Neighborhood Map:** reveals the Neighborhood and its Mobs.
  - **Borough Field Guide:** outlines the quadrants and the Mob level ranges.
- Ordinary Mob gear is mostly Misc. Junk.

**Popularity (Atlas p16; GMT Table 10):**
- Starts at 0 on the Second Floor. It matters from the Fourth Floor, when sponsors arrive.
- **+1 Popularity** (once each, on the Second Floor) for:
  - using an unconventional weapon;
  - reaching Charisma 10+;
  - solving a problem in an entertaining way;
  - doing something crazy or brave.
- **−1 Popularity** at the end of the Second Floor for each of these:
  - using the same big weapon all floor;
  - Charisma 5 or less;
  - being boring for 30+ hours;
  - entering the stairwell 30+ hours early;
  - grinding for more than 15 of the last 30 hours.
- **Interview show checks:**
  - Critical or Major Fail: −2 (or −1 and you anger the host).
  - Standard Fail: −1.
  - Near Miss: no change.
  - Success: +1.
  - Amazing Success or Critical Hit: +2 (or +1 for the whole party).
- **On shows,** crawlers have no HUD, gear, Spells or magic items, and may have to use their unenhanced Stats (RfS p51).

---

## 13. Building and running encounters (GMT p13–14; p270–272)

**Stat block format** (read it the same way for every Mob):
1. **Name, type and size.**
2. **Health Bar:** slots, each holding the CON mod, with the % shown above each slot.
3. **Level / Surprise (10 + INT mod + F) / Evade (10 + DEX mod + F) / Move (e.g. 20+S) / DR.**
4. **The 5 Stats** with their mods.
5. **Attacks:** "**X+F to hit**" (the crawler's Evade Difficulty), then damage dice + mod, damage type and range. Effects in italics usually trigger on an Evade Major Fail or worse. They come *on top of* the normal Major Fail (+F damage) or Critical Fail (double damage).

**Building a Mob:**
- **Stats:** base 1 in each Stat, plus 3 points per Level.
- **HB slots:** = Level (max 10).
- **DR:** = Floor (+1–2 if armored, −1–2 for casters).
- **Damage dice by level (Table 51):**
  - Levels 1–4: 1 die.
  - Levels 5–9: 2 dice.
- **Floor 1 benchmarks:**
  - Rat: L1, 1 slot, Evade 11+F, bite 12+F for 1d4+2.
  - Goblin: L2, 2 slots.
  - Bad Llama: L3, 3 slots.

**Building a Boss (Table 50):**
- **Stats:** base 5 in each Stat, plus points per Level by tier: Neighborhood 3, Borough 4, City 5, Province 6, Country 8, Floor 10.
- **HB slots:**
  - Neighborhood: 10+F.
  - Borough: 15+F.
  - City: 20+F.
  - Province: 25+F.
  - Country: 30+F.
  - Floor: 40+F.
- **Level:** use the next row of Table 51 below the floor's Mobs. On the First Floor that means **Level 5–9** with 2 damage dice; Neighborhood Bosses sit at the low end. Example: the Hoarder is L7, with 11 slots of 4.
- **Actions:** Bosses take 1 Action per crawler.

**Encounter size (GMT Table 3), Mobs per party size:**

| Party size | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|
| Weak (50%) | 1 | 2 | 2 | 3 | 3 | 4 |
| Moderate (100%) | 2 | 3 | 4 | 5 | 6 | 7 |
| Strong (150%) | 3 | 5 | 6 | 8 | 9 | 11 |
| Overwhelming (200%) | 4+ | 6+ | 8+ | 10+ | 12+ | 14+ |

- Adjust on the fly: reinforcements, rival Mobs, or a Mob grabbing a fallen crawler's weapon and running off.

**Fixed Difficulties on the First Floor (F = 1), for quick reference:**
- Stat Check: 11.
- Unopposed check: 12.
- Opposed check: 10 + target's Stat mod + 1 (so at least 12).
- Mob Evade and attack values are always 10 + mod + 1, so they're 12 or more.

---

## 14. Instructions for the AI assistant

- **Follow the formulas above exactly.**
  - Health is a 10-slot Health Bar worth the CON mod per slot, never "HP = …".
  - Mana is the Enhanced INT score.
  - Evade is d20 + DEX mod rolled by the player.
  - The GM never rolls d20s.
- **In combat rulings, use the five-step round** (declare → react → resolve → crawler actions → clean up). Never ask anyone to roll initiative unless it's crawler-vs-crawler PvP.
- **When building a Session 0 character:**
  - Use the background, skill-rank, and stat rules in section 3.
  - Only list skills at Rank 1+.
  - Leave `[TBD]` for choices the player hasn't made.
- **Use DCC terms.** There's no Agility Stat or Athletics Skill: use Dex, Climbing, Jumping or Running. There are no "DC N" saving throws: name the check type and work out its Difficulty from section 4 or 13. HP becomes Health Bar slots, and currency is gold.
- **Tutorial Floor facts:**
  - The First Floor has no gold and no audience: reward with achievements, loot boxes and AI Favor, not Popularity.
  - Popularity begins on the Second Floor.
  - Levels come from play time and Bosses (section 11).
- **Write Mobs and Bosses in the stat block format in section 13.**
- **If something isn't covered here,** say so and point to the relevant page of the Core Rulebook or Starter Set book instead of inventing a rule.
