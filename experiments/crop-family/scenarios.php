<?php

// SPDX-License-Identifier: GPL-2.0-or-later

/**
 * Four plant_type term import scenarios against a live farmOS.
 *
 * Run: PATCHED=0|1 drush php:script scenarios.php
 * Prints one RESULT line per scenario, then exits non-zero if any scenario does
 * not match what is expected for the given PATCHED value.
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
$dir = 'public://exp';
\Drupal::service('file_system')->prepareDirectory($dir, 1);

// A crop family term for the valid-reference scenario.
Term::create(['name' => 'Nightshade', 'vid' => 'crop_family'])->save();

// label => [csv, expected outcome before the fix, expected outcome after].
$scenarios = [
  'A omitted column' => ["name,description\nA-Almond,x\n", 'TypeError', 'imported=1 messages=0 family=-'],
  'B blank value' => ["name,description,crop family\nB-Almond,x,\n", 'imported=1 messages=0 family=-', 'imported=1 messages=0 family=-'],
  'C valid reference' => ["name,description,crop family\nC-Potato,x,Nightshade\n", 'imported=1 messages=0 family=Nightshade', 'imported=1 messages=0 family=Nightshade'],
  'D invalid reference' => ["name,description,crop family\nD-Tomato,x,Nonexistent\n", 'imported=0 messages=1 family=-', 'imported=0 messages=1 family=-'],
];

$failed = FALSE;
$i = 0;
foreach ($scenarios as $label => [$csv, $before, $after]) {
  $i++;
  $name = "scenario$i.csv";
  file_put_contents(\Drupal::service('file_system')->realpath($dir) . "/$name", $csv);
  File::create(['uid' => 1, 'status' => 1, 'filename' => $name, 'uri' => "$dir/$name", 'filemime' => 'text/csv'])->save();
  $migration = $manager->createInstance('csv_taxonomy_term:plant_type', ['source' => ['path' => "$dir/$name"]]);
  $migration->setStatus(MigrationInterface::STATUS_IDLE);
  $imported_before = (int) $migration->getIdMap()->importedCount();
  $messages_before = (int) $migration->getIdMap()->messageCount();
  try {
    (new MigrateExecutable($migration, new MigrateMessage()))->import();
    $map = $migration->getIdMap();
    $msgs = [];
    foreach ($map->getMessages() as $m) {
      $msgs[] = $m->message;
    }
    $terms = $etm->getStorage('taxonomy_term')->loadByProperties(['vid' => 'plant_type', 'name' => explode(',', explode("\n", $csv)[1])[0]]);
    $family = '-';
    if ($terms) {
      $refs = reset($terms)->get('crop_family')->referencedEntities();
      $family = $refs ? $refs[0]->label() : '-';
    }
    // The id map is shared by every run of this migration, so report this run's delta.
    $outcome = sprintf('imported=%d messages=%d family=%s', $map->importedCount() - $imported_before, $map->messageCount() - $messages_before, $family);
    $detail = implode('; ', $msgs);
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
echo $failed ? "SCENARIOS MISMATCH\n" : "SCENARIOS AS EXPECTED\n";
if ($failed) {
  exit(1);
}
