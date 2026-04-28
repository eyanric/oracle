// Shared types between main process and renderer

export interface MetricWeights {
  survivability: number
  dps: number
  speed: number
  consistency: number
}

export interface AnalysisParams {
  league: string
  characterClass: string
  skills: string[]
  supportGems: string[]
  items: string[]
  passives: string[]
  atlas: string[]
  bandit: string
  pantheonMajor: string
  pantheonMinor: string
  search: string
  weights: MetricWeights
}

export interface BuildScore {
  total: number
  survivability: number
  dps: number
  speed: number
  consistency: number
}

export interface BuildResult {
  character: string
  account: string
  class: string
  level: number
  rank: number
  score: BuildScore
  main_skill: string | null
  ninja_url: string | null
  life: number | null
  energy_shield: number | null
  effective_hp: number | null
  dps: number | null
}

export interface CraftPriorityMod {
  mod: string
  display: string
  frequency: number
  avg_value: number
  max_value: number
  craftable: boolean
}

export interface UniqueItemModGroup {
  item_name: string
  adoption: number
  mods: CraftPriorityMod[]
}

export interface OptimalBuildData {
  main_skill: string
  support_gems: string[]
  items_by_slot: Record<string, { name: string; adoption: number }>
  craft_priorities: Record<string, CraftPriorityMod[]>
  keystones: string[]
  ascendancy: string[]
  passive_nodes_count: number
  expected_survivability: {
    life: number
    energy_shield: number
    armour?: number
    evasion?: number
    effective_hp: number
  }
  expected_dps: {
    total_dps: number
    main_skill: string
  }
  rationale: string[]
  based_on_builds: number
}

export interface PopulationStats {
  count: number
  mean_life: number
  median_life: number
  mean_es: number
  mean_ehp: number
  mean_dps: number
  median_dps: number
  top_skills: [string, number][]
  top_ascendancy_nodes: [string, number][]
  top_items_by_slot: Record<string, [string, number][]>
  top_flask_types?: [string, number][]
  top_unique_item_mods_by_slot: Record<string, UniqueItemModGroup[]>
  node_heatmap?: Record<string, number>
}

export interface AnalysisResult {
  optimal: OptimalBuildData
  population: PopulationStats
  leaderboard: BuildResult[]
}

export interface LogEntry {
  id: string
  timestamp: string
  level: 'info' | 'warn' | 'error' | 'debug' | 'success'
  message: string
}

export interface AnalysisProgress {
  stage: string
  current: number
  total: number
}

export interface FilterValues {
  items: string[]
}

export interface OracleSettings {
  pythonPath: string
  projectPath: string
  defaultLeague: string
  defaultClass: string
  defaultSkills: string[]
  defaultSupportGems: string[]
  defaultItems: string[]
  defaultPassives: string[]
  defaultAtlas: string[]
  defaultBandit: string
  defaultPantheonMajor: string
  defaultPantheonMinor: string
  defaultSearch: string
  cacheTtlSeconds: number
  weights: MetricWeights
  gggClientId: string
  gggClientSecret: string
}

export const DEFAULT_SETTINGS: OracleSettings = {
  pythonPath: 'python',
  projectPath: '',
  defaultLeague: 'Mirage',
  defaultClass: 'Chieftain',
  defaultSkills: ['Righteous Fire'],
  defaultSupportGems: [],
  defaultItems: [],
  defaultPassives: [],
  defaultAtlas: [],
  defaultBandit: '',
  defaultPantheonMajor: '',
  defaultPantheonMinor: '',
  defaultSearch: '',
  cacheTtlSeconds: 86400,
  weights: {
    survivability: 0.40,
    dps: 0.35,
    speed: 0.10,
    consistency: 0.15,
  },
  gggClientId: '',
  gggClientSecret: '',
}

export const POE1_CLASSES = [
  // Base classes
  'Marauder', 'Duelist', 'Ranger', 'Shadow', 'Witch', 'Templar', 'Scion',
  // Marauder
  'Juggernaut', 'Berserker', 'Chieftain',
  // Duelist
  'Slayer', 'Gladiator', 'Champion',
  // Ranger
  'Deadeye', 'Raider', 'Pathfinder',
  // Shadow
  'Assassin', 'Saboteur', 'Trickster',
  // Witch
  'Necromancer', 'Elementalist', 'Occultist',
  // Templar
  'Inquisitor', 'Hierophant', 'Guardian',
  // Scion
  'Ascendant',
]

export const COMMON_LEAGUES = [
  'Mirage', 'MirageHC', 'MirageSSF', 'MirageHCSSF',
  'Standard', 'Hardcore', 'SSF Standard', 'SSF Hardcore',
]

export const POE1_SKILLS = [
  // Fire
  'Righteous Fire', 'Firestorm', 'Fireball', 'Flame Surge', 'Flameblast', 'Incinerate',
  'Flame Dash', 'Infernal Blow', 'Molten Strike', 'Magma Orb', 'Lava Lash',
  'Explosive Arrow', 'Burning Arrow', 'Scorching Ray', 'Wave of Conviction',
  // Cold
  'Ice Nova', 'Glacial Hammer', 'Glacial Cascade', 'Cold Snap', 'Frostbolt',
  'Freezing Pulse', 'Winter Orb', 'Arctic Armour', 'Vortex', 'Ice Crash',
  'Bladefall', 'Blade Blast', 'Frost Blades', 'Frost Bomb',
  // Lightning
  'Lightning Tendrils', 'Arc', 'Ball Lightning', 'Discharge', 'Spark',
  'Storm Call', 'Lightning Strike', 'Lightning Arrow', 'Storm Brand',
  'Tempest Shield', 'Voltaxic Burst',
  // Physical
  'Ground Slam', 'Sunder', 'Earthquake', 'Cleave', 'Cyclone', 'Sweep',
  'Shield Crush', 'Lacerate', 'Perforate', 'Bladestorm', 'Reave',
  'Double Strike', 'Dual Strike', 'Dominating Blow', 'Vengeance',
  'Retaliation', 'Reckoning', 'Vigilant Strike',
  // Chaos
  'Toxic Rain', 'Caustic Arrow', 'Blight', 'Contagion', 'Essence Drain',
  'Soulrend', 'Bane', 'Vaal Blight', 'Death Aura', 'Withering Step',
  // Projectile
  'Rain of Arrows', 'Split Arrow', 'Barrage', 'Tornado Shot', 'Puncture',
  'Scourge Arrow', 'Artillery Ballista', 'Siege Ballista', 'Shrapnel Ballista',
  'Kinetic Blast', 'Power Siphon', 'Ethereal Knives', 'Spectral Throw',
  'Spectral Shield Throw', 'Galvanic Arrow', 'Cobra Lash',
  // Melee — Slam / Strike
  'Consecrated Path', 'Heavy Strike', 'Static Strike', 'Tectonic Slam',
  'Ancestral Call', 'Boneshatter', 'Exsanguinate', 'Flicker Strike',
  'Frenzy', 'Hollow Palm Technique', 'Serrated Fossil Strike',
  // Minion
  'Raise Zombie', 'Raise Spectre', 'Summon Skeletons', 'Summon Raging Spirit',
  'Summon Stone Golem', 'Summon Lightning Golem', 'Summon Ice Golem',
  'Summon Flame Golem', 'Summon Chaos Golem', 'Summon Holy Relic',
  'Animate Weapon', 'Animate Guardian', 'Carrion Golem', 'Spellslinger',
  // Trap / Mine / Totem
  'Mirror Arrow', 'Tornado Totem', 'Searing Bond', 'Shockwave Totem',
  'Ancestral Warchief', 'Ancestral Protector', 'Spell Totem',
  'Bear Trap', 'Fire Trap', 'Lightning Trap', 'Seismic Trap', 'Charged Trap',
  'Cluster Trap', 'High-Impact Mine', 'Pyroclast Mine',
  'Blastchain Mine', 'Volatile Dead Mine',
  // Spell — Other
  'Bone Offering', 'Flesh Offering', 'Spirit Offering', 'Desecrate',
  'Volatile Dead', 'Corpse Explosion', 'Armageddon Brand', 'Holy Flame Totem',
  'Purifying Flame', 'Penance Brand', 'Blade Vortex', 'Poets Pen',
  'Crackling Lance', 'Glacial Cascade', 'Kinetic Bolt',
  // Warcry
  'Warcry', 'Infernal Cry', "Battlemage's Cry", 'Intimidating Cry',
  'Seismic Cry', 'Rallying Cry', "General's Cry",
].sort()

export const ITEM_SLOTS = [
  'helm', 'body', 'gloves', 'boots',
  'weapon', 'offhand',
  'ring1', 'ring2', 'amulet', 'belt',
  'flask1', 'flask2', 'flask3', 'flask4', 'flask5',
]

export const POE1_SUPPORT_GEMS = [
  'Empower', 'Enhance', 'Faster Casting', 'Faster Attacks', 'Increased Area of Effect', 'Increased Critical Strikes',
  'Increased Duration', 'Added Fire Damage', 'Added Cold Damage', 'Added Lightning Damage', 'Controlled Destruction',
  'Greater Multiple Projectiles', 'Spell Echo', 'Deadly Ailments', 'Vicious Projectiles', 'Elemental Focus',
  'Cast on Critical Strike', 'Cast on Melee Kill', 'Faster Projectiles', 'Point Blank', 'Pulverise', 'Maim', 'Brutality',
  'Concentrated Effect', 'Increased Critical Damage', 'Hypothermia', 'Cold Penetration', 'Elemental Penetration',
  'Life Gain on Hit', 'Mana Leech', 'Cast When Damage Taken', 'Blood Magic', 'Physical to Lightning', 'Physical to Lightning',
  'Awakened Faster Attacks', 'Awakened Increased Area of Effect', 'Awakened Added Lightning Damage',
].sort()

export const POE1_BANDITS = ['None', 'Alira', 'Oak', 'Kleptomania']

export const POE1_PANTHEON_MAJORS = [
  'Soul of Arakaali', 'Soul of Brine King', 'Soul of Lunaris', 'Soul of Solaris',
  'Soul of Ryslatha', 'Soul of Shakari', 'Soul of Garukhan', 'Soul of Tukohama',
].sort()

export const POE1_PANTHEON_MINORS = [
  'Soul of Abberath', 'Soul of Dreeg', 'Soul of Gruthkul', 'Soul of Lunaris',
  'Soul of Ryslatha', 'Soul of Tukohama', 'Soul of Yugul',
].sort()

// Notable unique items that may not appear in the poe.ninja economy API for a
// given league but are still commonly filtered for in build analysis.
export const NOTABLE_UNIQUE_ITEMS: string[] = [
  // Breach body armours — base and Foulborn variants
  'Skin of the Loyal',
  'Skin of the Lords',
  'Foulborn Skin of the Loyal',
  'Foulborn Skin of the Lords',
  // Belts
  'Mageblood',
  'Foulborn Mageblood',
  'Headhunter',
  'Foulborn Headhunter',
  // Helmets
  'Starkonja\'s Head',
  'Devoto\'s Devotion',
  'Rat\'s Nest',
  'Foulborn Devoto\'s Devotion',
  // Shields
  'Rathpith Globe',
  'Foulborn Rathpith Globe',
  'Aegis Aurora',
  'Foulborn Aegis Aurora',
  'Mjölner',
  // Boots
  'Kaom\'s Roots',
  'Blight\'s End',
  'Annihilation\'s Approach',
  'Foulborn Annihilation\'s Approach',
  // Gloves
  'Shaper\'s Touch',
  'Shadows and Dust',
  // Amulets
  'Astramentis',
  'Aul\'s Uprising',
  'Replica Dragonfang\'s Flight',
  'Karui Ward',
  // Rings
  'Circle of Guilt',
  'Circle of Anguish',
  'Circle of Regret',
  'Circle of Fear',
  'Circle of Nostalgia',
  // Jewels
  'Watcher\'s Eye',
  'Militant Faith',
  'Elegant Hubris',
  'Lethal Pride',
  'Glorious Vanity',
  'Brutal Restraint',
  'Thread of Hope',
].sort()
