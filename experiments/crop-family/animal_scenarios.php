<?php

// SPDX-License-Identifier: GPL-2.0-or-later

/**
 * Animal asset importer: the required "animal type" field, with and without the column.
 *
 * Run: PATCHED=0|1 drush php:script animal_scenarios.php
 * Confirms the fix does not make invalid animal records importable and records the
 * exact validation message. Exits non-zero if an outcome differs from expectations.
 */

use Drupal\file\Entity\File;
use Drupal\migrate\MigrateExecutable;
use Drupal\migrate\MigrateMessage;
use Drupal\migrate\Plugin\MigrationInterface;
use Drupal\taxonomy\Entity\Term;
use Drupal\user\Entity\User;

$patched = getenv('PATCHED') === '1';
\Drupal::service('account_switcher')->switchTo(User::load(1));
$manager = \Drupal::service('plugin.manager.migration');
$etm = \Drupal::entityTypeManager();
$dir = 'public://animals';
\Drupal::service('file_system')->prepareDirectory($dir, 1);
Term::create(['name' => 'Sheep', 'vid' => 'animal_type'])->save();

// label => [csv, outcome before the fix, outcome after the fix].
$none = 'imported=0 messages=1';
$scenarios = [
  'E animal type column omitted' => ["name\nE-Ewe\n", 'TypeError', $none],
  'F animal type blank' => ["name,animal type\nF-Ewe,\n", $none, $none],
  'G animal type valid' => ["name,animal type\nG-Ewe,Sheep\n", 'imported=1 messages=0', 'imported=1 messages=0'],
  'H animal type not found' => ["name,animal type\nH-Ewe,Nonexistent\n", $none, $none],
];

$failed = FALSE;
$i = 0;
foreach ($scenarios as $label => [$csv, $before, $after]) {
  $name = 'animal' . (++$i) . '.csv';
  file_put_contents(\Drupal::service('file_system')->realpath($dir) . "/$name", $csv);
  File::create(['uid' => 1, 'status' => 1, 'filename' => $name, 'uri' => "$dir/$name", 'filemime' => 'text/csv'])->save();
  $migration = $manager->createInstance('csv_asset:animal', ['source' => ['path' => "$dir/$name"]]);
  $migration->setStatus(MigrationInterface::STATUS_IDLE);
  $map = $migration->getIdMap();
  $imported_before = (int) $map->importedCount();
  $messages_before = (int) $map->messageCount();
  try {
    (new MigrateExecutable($migration, new MigrateMessage()))->import();
    $msgs = [];
    foreach ($map->getMessages() as $m) {
      $msgs[] = $m->message;
    }
    // Messages accumulate across runs of this migration; show only this run's.
    $msgs = array_slice($msgs, $messages_before);
    $outcome = sprintf('imported=%d messages=%d', $map->importedCount() - $imported_before, $map->messageCount() - $messages_before);
    $detail = implode(' || ', $msgs);
  }
  catch (\Throwable $e) {
    $outcome = (new \ReflectionClass($e))->getShortName();
    $detail = $e->getMessage();
  }
  $expected = $patched ? $after : $before;
  $match = $outcome === $expected;
  $failed = $failed || !$match;
  printf("RESULT patched=%d | %s | outcome: %s | expected: %s | %s | %s\n", $patched, $label, $outcome, $expected, $match ? 'AS-EXPECTED' : 'MISMATCH', $detail);
}

$names = array_map(fn($a) => $a->label(), $etm->getStorage('asset')->loadByProperties(['type' => 'animal']));
sort($names);
$ok = $names === ['G-Ewe'];
$failed = $failed || !$ok;
printf("ANIMAL ASSETS CREATED: %s | %s\n", implode(', ', $names) ?: '(none)', $ok ? 'AS-EXPECTED (only the valid record)' : 'MISMATCH');
if ($failed) {
  exit(1);
}
