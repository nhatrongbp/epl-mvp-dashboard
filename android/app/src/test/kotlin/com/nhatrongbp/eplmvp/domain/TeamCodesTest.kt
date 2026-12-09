package com.nhatrongbp.eplmvp.domain

import org.junit.Assert.assertEquals
import org.junit.Test

class TeamCodesTest {
    @Test
    fun `current premier league clubs are mapped`() {
        assertEquals(23, TeamCodes.nameToCode.size)
        assertEquals("ARS", TeamCodes.prefix("Arsenal"))
        assertEquals("BHA", TeamCodes.prefix("Brighton and Hove Albion"))
        assertEquals("COV", TeamCodes.prefix("Coventry City"))
    }

    @Test
    fun `unknown teams fall back to the first three characters`() {
        assertEquals("Wre", TeamCodes.prefix("Wrexham"))
        assertEquals("", TeamCodes.prefix(""))
    }

    @Test
    fun `full club name is available for UI labels`() {
        assertEquals("Aston Villa", TeamCodes.displayName("AVL"))
        assertEquals("ZZZ", TeamCodes.displayName("ZZZ"))
    }
}
