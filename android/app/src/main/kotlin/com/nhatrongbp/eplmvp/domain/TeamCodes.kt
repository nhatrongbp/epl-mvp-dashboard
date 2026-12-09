package com.nhatrongbp.eplmvp.domain

/**
 * Team mapping mirrored from `player_stats.TEAM_NAME_MAP`.
 *
 * Update both projects when a club is promoted or relegated.
 */
object TeamCodes {
    val nameToCode: Map<String, String> = mapOf(
        "Arsenal" to "ARS",
        "Aston Villa" to "AVL",
        "Bournemouth" to "BOU",
        "Brentford" to "BRE",
        "Brighton and Hove Albion" to "BHA",
        "Chelsea" to "CHE",
        "Crystal Palace" to "CRY",
        "Everton" to "EVE",
        "Fulham" to "FUL",
        "Liverpool" to "LIV",
        "Manchester City" to "MCI",
        "Manchester United" to "MUN",
        "Newcastle United" to "NEW",
        "Nottingham Forest" to "NFO",
        "Tottenham Hotspur" to "TOT",
        "West Ham United" to "WHU",
        "Wolverhampton Wanderers" to "WOL",

        // Promoted from the Championship 2024-25.
        "Burnley" to "BUR",
        "Leeds United" to "LEE",
        "Sunderland" to "SUN",

        // Promoted from the Championship 2025-26.
        "Coventry City" to "COV",
        "Hull City" to "HUL",
        "Ipswich Town" to "IPS",
    )

    /** Matches `TEAM_NAME_MAP.get(team_name, team_name[:3])` in Python. */
    fun prefix(teamName: String): String = nameToCode[teamName] ?: teamName.take(3)

    private val codeToName: Map<String, String> by lazy {
        nameToCode.entries.associate { (name, code) -> code to name }
    }

    /** Full club name for display; falls back to the code for unknown teams. */
    fun displayName(teamCode: String): String = codeToName[teamCode] ?: teamCode
}
