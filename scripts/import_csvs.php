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
