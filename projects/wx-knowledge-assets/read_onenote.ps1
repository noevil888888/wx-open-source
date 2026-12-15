param([Parameter(Mandatory=$true)][string]$CacheFile)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Emit($obj) { [Console]::WriteLine(($obj | ConvertTo-Json -Depth 8 -Compress)) }
try {
    $cached = @{}
    $j = Get-Content -LiteralPath $CacheFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($null -ne $j) { $j.PSObject.Properties | ForEach-Object { $cached[$_.Name] = $_.Value } }
    $app = New-Object -ComObject OneNote.Application
    $hierarchy = [string]''
    $app.GetHierarchy('', 4, [ref]$hierarchy, 2)
    [xml]$doc = $hierarchy
    $pages = $doc.SelectNodes("//*[local-name()='Page']")
    $counts = @{ notebooks=$doc.SelectNodes("//*[local-name()='Notebook']").Count; section_groups=$doc.SelectNodes("//*[local-name()='SectionGroup']").Count; sections=$doc.SelectNodes("//*[local-name()='Section']").Count }
    Emit @{event='structure';counts=$counts}
    foreach($page in $pages) {
        $id = $page.GetAttribute('ID')
        $stamp = $page.GetAttribute('lastModifiedTime')
        $title = $page.GetAttribute('name')
        $names = New-Object 'System.Collections.Generic.List[string]'
        $node = $page
        while ($null -ne $node -and $node.NodeType -eq [System.Xml.XmlNodeType]::Element) {
            if ($node.HasAttribute('name')) { $names.Insert(0,$node.GetAttribute('name')) }
            $node=$node.ParentNode
        }
        $location=$names -join '/'
        try {
            if ($stamp -and $cached.ContainsKey($id) -and $cached[$id] -eq $stamp) {
                Emit @{event='cached';id=$id;stamp=$stamp;title=$title;location=$location}
            } else {
                $content=[string]''
                # piFileType (4): include file type metadata, not binary payloads. xs2013 (2).
                $app.GetPageContent($id,[ref]$content,4,2)
                Emit @{event='page';id=$id;stamp=$stamp;title=$title;location=$location;xml=$content}
            }
        } catch { Emit @{event='error';location=$location;error=$_.Exception.Message;page_failed=$true} }
    }
} catch { Emit @{event='error';location='OneNote desktop';error=$_.Exception.Message}; exit 2 }
