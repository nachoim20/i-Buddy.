# Report only call controls found in the accessibility tree of the Teams process.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes

function New-ControlCondition([string[]] $Ids, [string[]] $Names) {
    $conditions = [System.Collections.Generic.List[System.Windows.Automation.Condition]]::new()
    foreach ($value in $Ids) {
        $conditions.Add([System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::AutomationIdProperty, $value,
            [System.Windows.Automation.PropertyConditionFlags]::IgnoreCase))
    }
    foreach ($value in $Names) {
        $conditions.Add([System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::NameProperty, $value,
            [System.Windows.Automation.PropertyConditionFlags]::IgnoreCase))
    }
    if ($conditions.Count -eq 1) { return $conditions[0] }
    return [System.Windows.Automation.OrCondition]::new($conditions.ToArray())
}

$hangup = New-ControlCondition @('hangup-button', 'hangup-button-split') @()
$callEnd = New-ControlCondition @() @('Hang up', 'Leave call', 'Salir de la llamada', 'Colgar')
$microphone = New-ControlCondition @('microphone-button', 'video-button', 'camera-button') @()
$answer = New-ControlCondition @('accept-audio-button', 'accept-video-button', 'answer-call-button') @(
    'Accept with audio', 'Accept with video', 'Answer call', 'Accept audio call', 'Accept video call',
    'Aceptar con audio', 'Aceptar con video', 'Contestar llamada', 'Responder llamada')
$decline = New-ControlCondition @('decline-call-button', 'reject-call-button') @(
    'Decline call', 'Decline', 'Rechazar llamada', 'Rechazar')
$children = [System.Windows.Automation.TreeScope]::Children
$descendants = [System.Windows.Automation.TreeScope]::Descendants
$root = [System.Windows.Automation.AutomationElement]::RootElement
$elementType = [System.Windows.Automation.AutomationElement]
$group = [System.Windows.Automation.PropertyCondition]::new(
    $elementType::ControlTypeProperty, [System.Windows.Automation.ControlType]::Group)
$chatCache = [System.Windows.Automation.CacheRequest]::new()
$chatCache.Add($elementType::AutomationIdProperty)
$chatCache.Add($elementType::BoundingRectangleProperty)
$chatCache.Add($elementType::IsOffscreenProperty)
$chatRow = [System.Windows.Automation.PropertyCondition]::new(
    $elementType::ControlTypeProperty, [System.Windows.Automation.ControlType]::TreeItem)
$listCache = [System.Windows.Automation.CacheRequest]::new()
$listCache.Add($elementType::AutomationIdProperty)
$listCache.Add($elementType::NameProperty)
$previousUnread = @{}
$recentMessages = [System.Collections.Generic.HashSet[long]]::new()
$startedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()

function Find-IncomingChatTimes($window, [long]$after, [long]$before) {
    if ($window.Current.IsOffscreen) { return }
    $activeCache = $chatCache.Activate()
    try { $groups = $window.FindAll($descendants, $group) } finally { $activeCache.Dispose() }
    $panes = @()
    $freshBodies = @()
    foreach ($node in $groups) {
        $id = $node.Cached.AutomationId
        if ($node.Cached.IsOffscreen) { continue }
        if ($id -like 'message-pane-*') {
            $rect = $node.Cached.BoundingRectangle
            if (!$rect.IsEmpty -and $rect.Width -ge 360) { $panes += $rect }
        } elseif ($id -match '^message-body-(\d{13})$') {
            $stamp = [long]$Matches[1]
            if ($stamp -gt $after -and $stamp -le $before) { $freshBodies += @($node) }
        }
    }
    foreach ($node in $freshBodies) {
        $body = $node.Cached.BoundingRectangle
        if ($body.IsEmpty) { continue }
        foreach ($pane in $panes) {
            if ($body.Top -lt $pane.Top -or $body.Bottom -gt $pane.Bottom) { continue }
            $left = $body.Left - $pane.Left
            $right = $pane.Right - $body.Right
            # Teams aligns received chat bubbles to the left and sent ones to the right in this layout.
            if ($left -ge 0 -and $left -le $pane.Width / 4 -and $right -ge $left + 32) {
                [long]($node.Cached.AutomationId.Substring('message-body-'.Length))
                break
            }
        }
    }
}

function Read-ChatListUnread($window, [hashtable]$states) {
    $handle = $window.Current.NativeWindowHandle
    if (!$handle) { return }
    $activeCache = $listCache.Activate()
    try { $rows = $window.FindAll($descendants, $chatRow) } finally { $activeCache.Dispose() }
    foreach ($row in $rows) {
        $id = $row.Cached.AutomationId
        if (!$id) { continue }
        $states["${handle}:$id"] = $row.Cached.Name -match '^(?:mensaje(?:s)? sin leer|unread(?: messages?)?|no le[i\u00ed]d[oa]s?)[\s.,():-]'
    }
}

function Test-NewUnreadChat([hashtable]$before, [hashtable]$after) {
    foreach ($key in $after.Keys) {
        if ($after[$key] -and $before.ContainsKey($key) -and !$before[$key]) { return $true }
    }
    return $false
}

while ($true) {
    $active = $false
    $ringing = $false
    $failed = $false
    $teamWindows = @()
    foreach ($process in @(Get-Process -Name 'ms-teams' -ErrorAction SilentlyContinue)) {
        try {
            $filter = [System.Windows.Automation.PropertyCondition]::new(
                [System.Windows.Automation.AutomationElement]::ProcessIdProperty, [int]$process.Id)
            foreach ($window in $root.FindAll($children, $filter)) {
                $teamWindows += @($window)
                if (!$active -and ($window.FindFirst($descendants, $hangup) -or (
                        $window.FindFirst($descendants, $callEnd) -and
                        $window.FindFirst($descendants, $microphone)))) {
                    $active = $true
                }
                if (!$active -and $window.FindFirst($descendants, $answer) -and
                        $window.FindFirst($descendants, $decline)) {
                    $ringing = $true
                }
            }
        } catch [System.Windows.Automation.ElementNotAvailableException] {
            continue
        } catch {
            $failed = $true
        }
    }
    if ($active) { [Console]::WriteLine('active') }
    elseif ($ringing) { [Console]::WriteLine('ringing') }
    elseif ($failed) { [Console]::WriteLine('unknown') }
    else { [Console]::WriteLine('idle') }
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $after = [Math]::Max($startedAt, $now - 12000)
    foreach ($stamp in @($recentMessages)) {
        if ($stamp -le $after) { [void]$recentMessages.Remove($stamp) }
    }
    $incoming = $false
    $currentUnread = @{}
    foreach ($window in $teamWindows) {
        try {
            foreach ($stamp in @(Find-IncomingChatTimes $window $after ($now + 2000))) {
                if ($recentMessages.Add($stamp)) { $incoming = $true }
            }
            Read-ChatListUnread $window $currentUnread
        } catch [System.Windows.Automation.ElementNotAvailableException] {
            continue
        } catch [System.InvalidOperationException] {
            continue
        }
    }
    if ($incoming -or (Test-NewUnreadChat $previousUnread $currentUnread)) { [Console]::WriteLine('chat') }
    $previousUnread = $currentUnread
    Start-Sleep -Milliseconds 900
}
