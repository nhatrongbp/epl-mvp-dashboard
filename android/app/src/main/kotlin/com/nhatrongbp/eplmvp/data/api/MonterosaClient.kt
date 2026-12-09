package com.nhatrongbp.eplmvp.data.api

/** Network boundary used by the fetch pipeline and by unit tests. */
interface MonterosaClient {
    suspend fun fetchListings(): List<ListingEvent>

    suspend fun fetchHistory(configId: String): HistoryDetail
}
