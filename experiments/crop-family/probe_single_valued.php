<?php

// SPDX-License-Identifier: GPL-2.0-or-later

/**
 * Finds CSV importer columns that pass an omitted column to a *_lookup plugin
 * without skip_on_empty, then tests each one by omitting only that column.
 *
 * Run: drush php:script probe_single_valued.php   (informational; always exits 0)
 */

use Drupal\file\Entity\File;
use Drupal\migrate\MigrateExecutable;
use Drupal\migrate\MigrateMessage;
use Drupal\migrate\Plugin\MigrationInterface;
use Drupal\user\Entity\User;

\Drupal::service('account_switcher')->switchTo(User::load(1));
$manager = \Drupal::service('plugin.manager.migration');
$dir = 'public://probe';
\Drupal::service('file_system')->prepareDirectory($dir, 1);
$lookups = ['term_lookup', 'asset_lookup', 'organization_lookup'];

$flagged = [];
foreach ($manager->getDefinitions() as $id => $def) {
  if (!preg_match('/^csv_(asset|log|taxonomy_term):/', $id)) {
    continue;
  }
  foreach ($def['process'] as $field => $chain) {
    if (is_string($chain)) {
      continue;
    }
    $chain = isset($chain['plugin']) ? [$chain] : $chain;
    $source = $chain[0]['source'] ?? NULL;
    $plugins = array_map(fn($p) => is_array($p) ? ($p['plugin'] ?? '') : '', $chain);
    $has_lookup = array_intersect($plugins, $lookups);
    if (!$source || !$has_lookup || in_array('skip_on_empty', $plugins, TRUE)) {
      continue;
    }
    $flagged[$id][$field] = $source;
  }
}

echo "Static: columns whose pipeline has a lookup plugin and no skip_on_empty:\n";
foreach ($flagged as $id => $fields) {
  foreach ($fields as $field => $source) {
    echo "  FLAGGED $id field=$field column='$source'\n";
  }
}
if (!$flagged) {
  echo "  (none)\n";
}

// Also test the two columns known to be affected, so the patched run still exercises them.
$tested = $flagged;
foreach ([['csv_taxonomy_term:plant_type', 'crop_family'], ['csv_asset:animal', 'animal_type']] as [$id, $field]) {
  $def = $manager->getDefinition($id);
  $chain = $def['process'][$field];
  $chain = isset($chain['plugin']) ? [$chain] : $chain;
  $tested[$id][$field] = $chain[0]['source'];
}
$flagged = $tested;

echo "Empirical: omit only that column (other flagged columns present but blank):\n";
$n = 0;
foreach ($flagged as $id => $fields) {
  foreach ($fields as $field => $source) {
    $header = array_merge(['name'], str_starts_with($id, 'csv_log:') ? ['timestamp'] : []);
    foreach ($fields as $f2 => $s2) {
      if ($f2 !== $field) {
        $header[] = $s2;
      }
    }
    $row = array_map(fn($h) => $h === 'timestamp' ? '2026-01-01' : ($h === 'name' ? 'probe' . $n : ''), $header);
    $fname = 'probe' . (++$n) . '.csv';
    $h = fopen(\Drupal::service('file_system')->realpath($dir) . "/$fname", 'w');
    fputcsv($h, $header, ',', '"', '');
    fputcsv($h, $row, ',', '"', '');
    fclose($h);
    File::create(['uid' => 1, 'status' => 1, 'filename' => $fname, 'uri' => "$dir/$fname", 'filemime' => 'text/csv'])->save();
    $migration = $manager->createInstance($id, ['source' => ['path' => "$dir/$fname"]]);
    $migration->setStatus(MigrationInterface::STATUS_IDLE);
    try {
      (new MigrateExecutable($migration, new MigrateMessage()))->import();
      $out = sprintf('no exception (imported=%d messages=%d)', $migration->getIdMap()->importedCount(), $migration->getIdMap()->messageCount());
    }
    catch (\Throwable $e) {
      $out = 'EXCEPTION ' . (new \ReflectionClass($e))->getShortName() . ': ' . $e->getMessage();
    }
    echo "  PROBE $id column='$source': $out\n";
  }
}
