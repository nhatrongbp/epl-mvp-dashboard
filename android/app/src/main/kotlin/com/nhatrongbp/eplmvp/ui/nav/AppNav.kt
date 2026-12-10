package com.nhatrongbp.eplmvp.ui.nav

import android.net.Uri
import androidx.annotation.StringRes
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.di.AppContainer
import com.nhatrongbp.eplmvp.ui.components.DashboardTopBar
import com.nhatrongbp.eplmvp.ui.components.TeamPickerSheet
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardViewModel
import com.nhatrongbp.eplmvp.ui.data.DataRoute
import com.nhatrongbp.eplmvp.ui.data.DataViewModel
import com.nhatrongbp.eplmvp.ui.matches.MatchDetailRoute
import com.nhatrongbp.eplmvp.ui.matches.MatchDetailViewModel
import com.nhatrongbp.eplmvp.ui.matches.MatchesRoute
import com.nhatrongbp.eplmvp.ui.players.PlayersRoute

private object Routes {
    const val PLAYERS = "players"
    const val MATCHES = "matches"
    const val DATA = "data"

    const val MATCH_DETAIL = "match/{season}/{configId}"

    fun matchDetail(season: String, configId: String): String =
        "match/${Uri.encode(season)}/${Uri.encode(configId)}"
}

private data class TopLevelDestination(
    val route: String,
    @param:StringRes val labelRes: Int,
    val icon: @Composable () -> Unit,
)

private val destinations = listOf(
    TopLevelDestination(Routes.PLAYERS, R.string.tab_players) {
        Icon(
            imageVector = Icons.Filled.Person,
            contentDescription = stringResource(R.string.content_tab_icon),
        )
    },
    TopLevelDestination(Routes.MATCHES, R.string.tab_matches) {
        Icon(
            imageVector = Icons.Filled.DateRange,
            contentDescription = stringResource(R.string.content_tab_icon),
        )
    },
    TopLevelDestination(Routes.DATA, R.string.tab_data) {
        Icon(
            imageVector = Icons.Filled.Storage,
            contentDescription = stringResource(R.string.content_tab_icon),
        )
    },
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MVPApp(container: AppContainer) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route
    val isMatchDetail = currentRoute == Routes.MATCH_DETAIL

    val dashboardFactory = remember(container) {
        DashboardViewModel.factory(container.matchRepository)
    }
    val dashboardViewModel: DashboardViewModel = viewModel(factory = dashboardFactory)
    val dashboardState by dashboardViewModel.uiState.collectAsStateWithLifecycle()

    var teamPickerOpen by rememberSaveable { mutableStateOf(false) }

    val dataFactory = remember(container) {
        DataViewModel.factory(
            repository = container.matchRepository,
            fetchManager = container.fetchManager,
            historyStore = container.settingsStore,
        )
    }
    val dataViewModel: DataViewModel = viewModel(factory = dataFactory)

    val navigateToTab: (String) -> Unit = { route ->
        navController.navigate(route) {
            popUpTo(navController.graph.findStartDestination().id) {
                saveState = true
            }
            launchSingleTop = true
            restoreState = true
        }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            when {
                isMatchDetail -> TopAppBar(
                    title = {
                        Text(
                            text = stringResource(R.string.matches_detail_title),
                            style = MaterialTheme.typography.titleLarge,
                        )
                    },
                    navigationIcon = {
                        IconButton(onClick = { navController.popBackStack() }) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                                contentDescription = stringResource(R.string.matches_detail_back),
                            )
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.background,
                    ),
                )

                currentRoute == Routes.DATA -> TopAppBar(
                    title = {
                        Text(
                            text = stringResource(R.string.tab_data),
                            style = MaterialTheme.typography.titleLarge,
                        )
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.background,
                    ),
                )

                else -> TopAppBar(
                    title = {
                        DashboardTopBar(
                            team = dashboardState.selectedTeam,
                            season = dashboardState.selectedSeason,
                            seasons = dashboardState.seasons,
                            onOpenTeamPicker = { teamPickerOpen = true },
                            onSelectSeason = dashboardViewModel::selectSeason,
                        )
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.background,
                    ),
                )
            }
        },
        bottomBar = {
            if (!isMatchDetail) {
                NavigationBar(
                    containerColor = MaterialTheme.colorScheme.surfaceContainer,
                ) {
                    destinations.forEach { destination ->
                        val selected = currentRoute == destination.route
                        NavigationBarItem(
                            selected = selected,
                            onClick = {
                                if (!selected) {
                                    navigateToTab(destination.route)
                                }
                            },
                            icon = {
                                destination.icon()
                            },
                            label = {
                                Text(stringResource(destination.labelRes))
                            },
                            colors = NavigationBarItemDefaults.colors(
                                indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                                selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                selectedTextColor = MaterialTheme.colorScheme.primary,
                            ),
                        )
                    }
                }
            }
        },
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = Routes.PLAYERS,
            modifier = Modifier.padding(innerPadding),
            enterTransition = { EnterTransition.None },
            exitTransition = { ExitTransition.None },
            popEnterTransition = { EnterTransition.None },
            popExitTransition = { ExitTransition.None },
        ) {
            composable(Routes.PLAYERS) {
                PlayersRoute(
                    viewModel = dashboardViewModel,
                    onOpenData = { navigateToTab(Routes.DATA) },
                )
            }
            composable(Routes.MATCHES) {
                MatchesRoute(
                    viewModel = dashboardViewModel,
                    onOpenData = { navigateToTab(Routes.DATA) },
                    onOpenTeamPicker = { teamPickerOpen = true },
                    onOpenMatch = { season, configId ->
                        navController.navigate(Routes.matchDetail(season, configId)) {
                            launchSingleTop = true
                        }
                    },
                )
            }
            composable(Routes.DATA) {
                DataRoute(viewModel = dataViewModel)
            }
            composable(
                route = Routes.MATCH_DETAIL,
                arguments = listOf(
                    navArgument("season") { type = NavType.StringType },
                    navArgument("configId") { type = NavType.StringType },
                ),
            ) { entry ->
                val season = entry.arguments?.getString("season").orEmpty()
                val configId = entry.arguments?.getString("configId").orEmpty()
                val detailFactory = remember(container, season, configId) {
                    MatchDetailViewModel.factory(
                        repository = container.matchRepository,
                        season = season,
                        configId = configId,
                    )
                }
                val detailViewModel: MatchDetailViewModel = viewModel(
                    key = "match-$season-$configId",
                    factory = detailFactory,
                )
                MatchDetailRoute(viewModel = detailViewModel)
            }
        }
    }

    if (teamPickerOpen) {
        TeamPickerSheet(
            teams = dashboardState.teams,
            selectedTeam = dashboardState.selectedTeam,
            season = dashboardState.selectedSeason,
            onSelect = { teamCode ->
                dashboardViewModel.selectTeam(teamCode)
                teamPickerOpen = false
            },
            onDismiss = { teamPickerOpen = false },
        )
    }
}
