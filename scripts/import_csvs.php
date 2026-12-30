<?php

// SPDX-License-Identifier: GPL-2.0-or-later

/**
 * Imports numbered CSV files with the farm_import_csv migrations, in file order.
 *
 * Run with: drush php:script import_csvs.php
 * Mirrors CsvImportTestBase::importCsv() from farmOS. Reports, per file, how many
 * CSV rows were actually imported, because lookups skip rows silently.
 */

use Drupal\file\Entity\File;
use Drupal\migrate\MigrateExecutable;
use Drupal\migrate\MigrateMessage;
use Drupal\user\Entity\User;

$dir = 'public://demo';
$real = \Drupal::service('file_system')->realpath($dir);
$files = glob($real . '/*.csv');
sort($files);
\Drupal::service('account_switcher')->switchTo(User::load(1));
$manager = \Drupal::service('plugin.manager.migration');

$failed = FALSE;
$expected = ['asset' => 0, 'log' => 0];
printf("%-34s %-34s %5s %8s %5s\n", 'file', 'migration', 'rows', 'imported', 'msgs');

foreach ($files as $path) {
  $name = basename($path);
  if (!preg_match('/^\d+_(terms|assets|logs)_([a-z0-9_]+)\.csv$/', $name, $m)) {
    echo "FAIL $name: unrecognized file name\n";
    $failed = TRUE;
    continue;
  }
  $bundle = explode('_', $m[2])[0];
  $id = ['terms' => "csv_taxonomy_term:{$m[2]}", 'assets' => "csv_asset:$bundle", 'logs' => "csv_log:$bundle"][$m[1]];

  $rows = 0;
  $h = fopen($path, 'r');
  fgetcsv($h, NULL, ',', '"', '');
  while (($r = fgetcsv($h, NULL, ',', '"', '')) !== FALSE) {
    if ($r !== [NULL]) {
      $rows++;
    }
  }
  fclose($h);
  if ($m[1] === 'assets') {
    $expected['asset'] += $rows;
  }
  if ($m[1] === 'logs') {
    $expected['log'] += $rows;
  }

  $uri = "$dir/$name";
  File::create(['uid' => 1, 'status' => 1, 'filename' => $name, 'uri' => $uri, 'filemime' => 'text/csv'])->save();
  try {
    $migration = $manager->createInstance($id, ['source' => ['path' => $uri]]);
    $result = (new MigrateExecutable($migration, new MigrateMessage()))->import();
    $imported = (int) $migration->getIdMap()->importedCount();
    $msgs = (int) $migration->getIdMap()->messageCount();
  }
  catch (\Throwable $e) {
    printf("%-34s %-34s %5d %8s %5s  EXCEPTION: %s\n", $name, $id, $rows, '-', '-', $e->getMessage());
    $failed = TRUE;
    continue;
  }
  $ok = $result === 1 && $imported === $rows && $msgs === 0;
  printf("%-34s %-34s %5d %8d %5d  %s\n", $name, $id, $rows, $imported, $msgs, $ok ? 'ok' : "FAIL (result=$result)");
  $failed = $failed || !$ok;
}

$etm = \Drupal::entityTypeManager();
foreach ($expected as $type => $want) {
  $have = (int) $etm->getStorage($type)->getQuery()->accessCheck(FALSE)->count()->execute();
  echo "$type entities: expected $want, found $have\n";
  $failed = $failed || $have !== $want;
}
$no_asset = 0;
foreach ($etm->getStorage('log')->loadMultiple() as $log) {
  $no_asset += $log->get('asset')->isEmpty() ? 1 : 0;
}
echo "logs without an asset reference: $no_asset\n";
$failed = $failed || $no_asset > 0;

// Optional: compare the database with expected.json (written by select_scenario.py).
// Checks exact name sets (nothing missing, nothing extra, no duplicates) and the
// relationships of every record, so a silently skipped or mis-linked row is caught.
$expected_path = $real . '/expected.json';
if (is_file($expected_path)) {
  $exp = json_decode(file_get_contents($expected_path), TRUE);
  $diffs = [];
  $compared = 0;
  $names = fn(array $entities) => array_map(fn($e) => $e->label(), $entities);
  $cmp = function ($what, $want, $have) use (&$diffs, &$compared) {
    $compared++;
    sort($want);
    sort($have);
    if ($want !== $have) {
      $diffs[] = "$what: expected [" . implode('; ', $want) . "], found [" . implode('; ', $have) . "]";
    }
  };

  $terms = [];
  foreach ($etm->getStorage('taxonomy_term')->loadMultiple() as $t) {
    $terms[$t->bundle()][] = $t->label();
  }
  foreach (array_unique(array_merge(array_keys($exp['terms']), ['plant_type', 'season', 'equipment_type'])) as $vocab) {
    $cmp("terms in $vocab", $exp['terms'][$vocab] ?? [], $terms[$vocab] ?? []);
  }

  $assets = [];
  $dup = [];
  foreach ($etm->getStorage('asset')->loadMultiple() as $a) {
    $dup[$a->label()] = ($dup[$a->label()] ?? 0) + 1;
    $assets[$a->label()] = $a;
  }
  $cmp('asset names', array_keys($exp['assets']), array_keys($assets));
  $cmp('duplicate asset names', [], array_keys(array_filter($dup, fn($n) => $n > 1)));
  foreach ($exp['assets'] as $name => $want) {
    if (!isset($assets[$name])) {
      continue;
    }
    $a = $assets[$name];
    $cmp("$name bundle", [$want['bundle']], [$a->bundle()]);
    $cmp("$name parents", $want['parents'], $names($a->get('parent')->referencedEntities()));
    foreach (['plant_type', 'season', 'equipment_type'] as $f) {
      if ($a->hasField($f)) {
        $cmp("$name $f", array_filter([$want[$f]]), $names($a->get($f)->referencedEntities()));
      }
    }
  }

  $logs = [];
  $dup = [];
  foreach ($etm->getStorage('log')->loadMultiple() as $l) {
    $dup[$l->label()] = ($dup[$l->label()] ?? 0) + 1;
    $logs[$l->label()] = $l;
  }
  $cmp('log names', array_keys($exp['logs']), array_keys($logs));
  $cmp('duplicate log names', [], array_keys(array_filter($dup, fn($n) => $n > 1)));
  foreach ($exp['logs'] as $name => $want) {
    if (!isset($logs[$name])) {
      continue;
    }
    $l = $logs[$name];
    $cmp("$name bundle", [$want['bundle']], [$l->bundle()]);
    $cmp("$name assets", $want['assets'], $names($l->get('asset')->referencedEntities()));
    $cmp("$name locations", $want['locations'], $names($l->get('location')->referencedEntities()));
    $cmp("$name equipment", $want['equipment'], $l->hasField('equipment') ? $names($l->get('equipment')->referencedEntities()) : []);
  }
  printf("expected.json (%s): %d comparisons, %d mismatches\n", implode(' + ', $exp['scenarios']), $compared, count($diffs));
  foreach ($diffs as $d) {
    echo "  MISMATCH $d\n";
  }
  $failed = $failed || $diffs;
}

// Informational only: current locations of plant assets.
try {
  $loc = \Drupal::service('asset.location');
  foreach ($etm->getStorage('asset')->loadByProperties(['type' => 'plant']) as $plant) {
    $names = array_map(fn($a) => $a->label(), $loc->getLocation($plant));
    echo "location of {$plant->label()}: " . ($names ? implode(', ', $names) : '(none)') . "\n";
  }
}
catch (\Throwable $e) {
  echo "location check skipped: {$e->getMessage()}\n";
}

if ($failed) {
  echo "IMPORT TEST FAILED\n";
  exit(1);
}
echo "IMPORT TEST PASSED\n";
